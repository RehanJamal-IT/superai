"""Coding tools: see project structure, read code with line numbers, make exact edits, get help from a coding model."""
import os

from core.config import config
from core.permissions import permissions
from core.runtime import runtime
from tools.registry import tool

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", ".idea", ".vscode",
             "models", "upgrades", "data", "recordings", "screenshots"}
CODE_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".json", ".md", ".bat", ".ps1", ".sql", ".cs",
            ".java", ".c", ".cpp", ".h", ".go", ".rs", ".php", ".mq5", ".mqh", ".mq4", ".yaml", ".yml", ".toml",
            ".txt", ".ini", ".cfg", ".sh"}


@tool("Show the file tree of a code project (skips .venv, node_modules, etc.) with line counts.",
      {"folder": ("string", "Project folder"), "max_files": ("integer", "default 300")})
def project_tree(folder, max_files=300):
    root = permissions.check_path(folder)
    permissions.require("read_files", f"Read project {folder}")
    out, n = [], 0
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not d.startswith("."))
        depth = os.path.relpath(dp, root).count(os.sep) + (0 if dp == root else 1)
        if dp != root:
            out.append("  " * (depth - 1) + os.path.basename(dp) + "/")
        for fn in sorted(fns):
            if os.path.splitext(fn)[1].lower() not in CODE_EXT:
                continue
            try:
                with open(os.path.join(dp, fn), "rb") as f:
                    lines = f.read().count(b"\n")
            except OSError:
                lines = "?"
            out.append("  " * depth + f"{fn}  ({lines} lines)")
            n += 1
            if n >= int(max_files or 300):
                return "\n".join(out) + "\n... (more files)"
    return "\n".join(out) or "No code files."


@tool("Read a code file WITH line numbers (use before editing).",
      {"path": ("string", "File path"), "start_line": ("integer", "default 1"), "end_line": ("integer", "default 400")})
def read_code(path, start_line=1, end_line=400):
    p = permissions.check_path(path)
    permissions.require("read_files", f"Read {path}")
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    s, e = max(1, int(start_line or 1)), min(len(lines), int(end_line or 400))
    body = "".join(f"{i:5}| {lines[i - 1]}" for i in range(s, e + 1))
    return f"{path}  (lines {s}-{e} of {len(lines)})\n{body}"


@tool("Edit a file by replacing an exact piece of text (copy old_text exactly from read_code, without the line "
      "numbers). Safer than rewriting the whole file. Set replace_all=true to change every occurrence.",
      {"path": ("string", "File path"), "old_text": ("string", "Exact existing text (must be unique)"),
       "new_text": ("string", "Replacement text"), "replace_all": ("boolean", "default false")})
def edit_file(path, old_text, new_text, replace_all=False):
    p = permissions.check_path(path)
    permissions.require("write_files", f"Edit {path}")
    _protect_self(p)
    with open(p, "r", encoding="utf-8") as f:
        src = f.read()
    count = src.count(old_text)
    if count == 0:
        return "ERROR: old_text not found. Read the file again with read_code and copy the text exactly."
    if count > 1 and not replace_all:
        return f"ERROR: old_text found {count} times. Add more surrounding lines so it is unique, or replace_all=true."
    new_src = src.replace(old_text, new_text) if replace_all else src.replace(old_text, new_text, 1)
    with open(p, "w", encoding="utf-8") as f:
        f.write(new_src)
    msg = f"Edited {path}: replaced {count if replace_all else 1} place(s)."
    if p.lower().endswith(".py"):
        import py_compile
        try:
            py_compile.compile(p, doraise=True)
            msg += " Python syntax OK."
        except py_compile.PyCompileError as e:
            msg += f"\nWARNING syntax error now: {e.msg}"
    return msg


def _protect_self(path):
    """SuperAI does not edit its own program files."""
    from core.config import ROOT
    root = os.path.normcase(os.path.abspath(ROOT))
    p = os.path.normcase(os.path.abspath(path))
    if p.startswith(root + os.sep) and p.endswith((".py", ".bat")):
        raise PermissionError("That is SuperAI's own program code - I don't change my own code. "
                              "Put your project in another folder (e.g. D:\\Projects).")


@tool("Ask the local CODING model (e.g. qwen3-coder) to write or fix code. Give it the task plus the relevant code. "
      "Falls back to the cloud expert if no coding model is installed.",
      {"task": ("string", "What to write/fix, including the relevant existing code and error messages")})
def ask_coder(task):
    from core.llm import OllamaProvider, cloud_brain, LLMError
    model = config.get("coding_model") or ""
    msgs = [{"role": "system", "content": "You are an expert software engineer. Return correct, complete, runnable "
                                          "code with short explanations. Keep the user's style."},
            {"role": "user", "content": task}]
    if model:
        runtime.emit("status", f"Asking coding model {model}...")
        try:
            return OllamaProvider(model).chat(msgs, temperature=0.2)["content"]
        except LLMError as e:
            runtime.emit("error", f"coding model: {e}")
    if config["mode"] != "local" and cloud_brain():
        runtime.emit("status", "Asking cloud expert for code...")
        return cloud_brain().chat(msgs)["content"]
    return "No coding model set (Settings > Brain > Coding model, e.g. qwen3-coder:30b) - write the code yourself."


@tool("Look at one or more pictures (photo, screenshot, chart, scanned document) with the local VISION brain and answer a question about them. "
      "Give full file paths.",
      {"paths": ("string", "one or more image file paths, separated by ;"),
       "question": ("string", "what to find out (default: describe and read all text)")})
def look_at_image(paths, question=""):
    from core import abilities
    ps = [p.strip().strip('"') for p in str(paths).replace("\n", ";").split(";") if p.strip()]
    return abilities.see(ps, question or "Describe this image in detail. Read all visible text exactly.")
