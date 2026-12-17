"""
LLM providers for SuperAI.

Internal message format = OpenAI style:
  {"role": "system|user|assistant|tool", "content": str,
   "tool_calls": [{"id","name","arguments"(dict)}], "tool_call_id": str, "images": [b64,...]}

Every provider returns: {"content": str, "tool_calls": [{"id","name","arguments"}]}
"""
import json
import re
import uuid
import requests

from core.config import config


class LLMError(Exception):
    pass


def _new_id():
    return "call_" + uuid.uuid4().hex[:12]


def _parse_args(a):
    if isinstance(a, dict):
        return a
    if not a:
        return {}
    try:
        return json.loads(a)
    except Exception:
        return {"_raw": a}


# ---------------------------------------------------------------- fallback parser
_TOOL_JSON = re.compile(r"```(?:json|tool)?\s*(\{.*?\})\s*```", re.S)


def extract_text_tool_calls(text):
    """For models that write tool calls as text: ```json {"tool": "...", "args": {...}}```"""
    calls = []
    for m in _TOOL_JSON.finditer(text or ""):
        try:
            obj = json.loads(m.group(1))
        except Exception:
            continue
        name = obj.get("tool") or obj.get("name")
        args = obj.get("args") or obj.get("arguments") or obj.get("parameters") or {}
        if name:
            calls.append({"id": _new_id(), "name": name, "arguments": _parse_args(args)})
    return calls


def strip_think(text):
    """Remove <think>...</think> blocks that reasoning models (qwen3) print."""
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


# ---------------------------------------------------------------- Ollama (local GPU)
class OllamaProvider:
    name = "local"

    def __init__(self, model=None, think=None):
        self.url = config["ollama_url"].rstrip("/")
        self.model = model or config["local_model"]
        self.think = think          # None = follow config llm_think; True/False = force (used by AIBrain abilities)

    def available(self):
        try:
            requests.get(self.url + "/api/tags", timeout=3)
            return True
        except Exception:
            return False

    def list_models(self):
        try:
            r = requests.get(self.url + "/api/tags", timeout=5)
            return [m["name"] for m in r.json().get("models", [])]
        except Exception:
            return []

    def _convert(self, messages):
        out = []
        for m in messages:
            msg = {"role": m["role"], "content": m.get("content") or ""}
            if m.get("images"):
                msg["images"] = m["images"]
            if m.get("tool_calls"):
                msg["tool_calls"] = [{"function": {"name": c["name"], "arguments": c["arguments"]}}
                                     for c in m["tool_calls"]]
            if m["role"] == "tool":
                msg["tool_name"] = m.get("name", "")
            out.append(msg)
        return out

    def _nothink(self, msgs):
        """Qwen3 family: when thinking is OFF also add the soft switch /no_think, because some builds ignore the API flag
        and print their reasoning ("Okay, the user wants...") as the answer."""
        want = bool(config.get("llm_think", False)) if self.think is None else bool(self.think)
        m = self.model.lower()
        if want or not any(k in m for k in ("qwen3", "aibrain")) or "vision" in m or "-vl" in m:
            return msgs
        if msgs and msgs[-1].get("role") == "user" and "/no_think" not in (msgs[-1].get("content") or ""):
            msgs = list(msgs)
            msgs[-1] = dict(msgs[-1], content=(msgs[-1].get("content") or "") + " /no_think")
        return msgs

    def chat(self, messages, tools=None, temperature=None):
        body = {
            "model": self.model,
            "messages": self._convert(self._nothink(messages)),
            "stream": False,
            "keep_alive": "30m",
            "think": bool(config.get("llm_think", False)) if self.think is None else bool(self.think),   # False = no slow "thinking" = fast replies
            "options": {"num_ctx": config["num_ctx"],
                        "temperature": config["temperature"] if temperature is None else temperature},
        }
        if tools:
            body["tools"] = tools
        try:
            r = requests.post(self.url + "/api/chat", json=body, timeout=900)
            if r.status_code != 200 and "think" in (r.text or "").lower():
                body.pop("think", None)                      # model doesn't accept the flag -> retry without
                r = requests.post(self.url + "/api/chat", json=body, timeout=900)
        except requests.ConnectionError:
            raise LLMError("Ollama is not running. Start it (ollama serve) or run install.bat.")
        if r.status_code != 200:
            raise LLMError(f"Ollama error {r.status_code}: {r.text[:400]}")
        msg = r.json().get("message", {})
        content = strip_think(msg.get("content", ""))
        calls = [{"id": _new_id(), "name": c["function"]["name"],
                  "arguments": _parse_args(c["function"].get("arguments"))}
                 for c in msg.get("tool_calls") or []]
        if not calls:
            calls = extract_text_tool_calls(content)
        return {"content": content, "tool_calls": calls}

    def embed(self, texts, model=None):
        model = model or config["embed_model"]
        r = requests.post(self.url + "/api/embed", json={"model": model, "input": texts}, timeout=300)
        if r.status_code != 200:
            raise LLMError(f"Embedding error: {r.text[:300]}")
        return r.json()["embeddings"]


# ---------------------------------------------------------------- OpenAI-compatible (OpenAI, Gemini, DeepSeek, Groq...)
class OpenAICompatProvider:
    def __init__(self, base_url, api_key, model, name="openai"):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.name = name

    def available(self):
        return bool(self.api_key and self.model)

    def _convert(self, messages):
        out = []
        for m in messages:
            if m["role"] == "tool":
                out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m.get("content", "")})
                continue
            msg = {"role": m["role"]}
            if m.get("images"):
                parts = [{"type": "text", "text": m.get("content") or ""}]
                for b64 in m["images"]:
                    parts.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}})
                msg["content"] = parts
            else:
                msg["content"] = m.get("content") or ""
            if m.get("tool_calls"):
                msg["tool_calls"] = [{"id": c["id"], "type": "function",
                                      "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                                     for c in m["tool_calls"]]
            out.append(msg)
        return out

    def chat(self, messages, tools=None, temperature=None):
        body = {"model": self.model, "messages": self._convert(messages)}
        if tools:
            body["tools"] = tools
        r = requests.post(self.base_url + "/chat/completions", json=body, timeout=600,
                          headers={"Authorization": "Bearer " + self.api_key})
        if r.status_code != 200:
            raise LLMError(f"{self.name} error {r.status_code}: {r.text[:400]}")
        msg = r.json()["choices"][0]["message"]
        calls = [{"id": c.get("id") or _new_id(), "name": c["function"]["name"],
                  "arguments": _parse_args(c["function"].get("arguments"))}
                 for c in msg.get("tool_calls") or []]
        return {"content": strip_think(msg.get("content") or ""), "tool_calls": calls}


# ---------------------------------------------------------------- Anthropic (Claude)
class AnthropicProvider:
    name = "claude"

    def __init__(self):
        self.api_key = config["anthropic_api_key"]
        self.model = config["anthropic_model"]

    def available(self):
        return bool(self.api_key)

    def _convert(self, messages):
        system, out = "", []
        for m in messages:
            role = m["role"]
            if role == "system":
                system += (m.get("content") or "") + "\n"
                continue
            if role == "tool":
                block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m.get("content") or ""}
                if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                    out[-1]["content"].append(block)
                else:
                    out.append({"role": "user", "content": [block]})
                continue
            blocks = []
            for b64 in m.get("images") or []:
                blocks.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}})
            if m.get("content"):
                blocks.append({"type": "text", "text": m["content"]})
            for c in m.get("tool_calls") or []:
                blocks.append({"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["arguments"]})
            if not blocks:
                blocks = [{"type": "text", "text": "(empty)"}]
            if out and out[-1]["role"] == role:
                out[-1]["content"].extend(blocks)
            else:
                out.append({"role": role, "content": blocks})
        return system.strip(), out

    def chat(self, messages, tools=None, temperature=None):
        system, msgs = self._convert(messages)
        body = {"model": self.model, "max_tokens": 8000, "system": system, "messages": msgs}
        if tools:
            body["tools"] = [{"name": t["function"]["name"], "description": t["function"]["description"],
                              "input_schema": t["function"]["parameters"]} for t in tools]
        r = requests.post("https://api.anthropic.com/v1/messages", json=body, timeout=600,
                          headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"})
        if r.status_code != 200:
            raise LLMError(f"Claude error {r.status_code}: {r.text[:400]}")
        content, calls = "", []
        for b in r.json().get("content", []):
            if b["type"] == "text":
                content += b["text"]
            elif b["type"] == "tool_use":
                calls.append({"id": b["id"], "name": b["name"], "arguments": b.get("input") or {}})
        return {"content": content, "tool_calls": calls}


# ---------------------------------------------------------------- factory
def local_brain():
    return OllamaProvider()


def local_eyes():
    return OllamaProvider(config["local_vision_model"])


def cloud_brain():
    """Return the configured cloud expert, or None if no API key set."""
    p = config["cloud_provider"]
    if p == "anthropic" and config["anthropic_api_key"]:
        return AnthropicProvider()
    if p == "openai" and config["openai_api_key"]:
        return OpenAICompatProvider("https://api.openai.com/v1", config["openai_api_key"],
                                    config["openai_model"], "chatgpt")
    if p == "gemini" and config["gemini_api_key"]:
        return OpenAICompatProvider("https://generativelanguage.googleapis.com/v1beta/openai",
                                    config["gemini_api_key"], config["gemini_model"], "gemini")
    if p == "custom" and config["custom_base_url"]:
        return OpenAICompatProvider(config["custom_base_url"], config["custom_api_key"],
                                    config["custom_model"], "custom")
    # fall back to any key that exists
    for prov in ("anthropic", "openai", "gemini"):
        if config[f"{prov}_api_key"]:
            config.data["cloud_provider"] = prov
            return cloud_brain()
    return None


def main_brain():
    if config["mode"] == "cloud":
        c = cloud_brain()
        if c:
            return c
    return local_brain()
