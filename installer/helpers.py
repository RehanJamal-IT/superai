"""
Build helpers for the offline installer.
  python installer\\helpers.py models              -> prints the model names SuperAI uses (from config.json)
  python installer\\helpers.py config <out.json>   -> writes a clean default config (no keys, no personal data)
  python installer\\helpers.py duckdb <dir>        -> downloads DuckDB's Excel extension into <dir> for offline use
  python installer\\helpers.py clean <app_dir>     -> removes test leftovers from the frozen app folder
"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = ("anthropic_api_key", "openai_api_key", "gemini_api_key", "custom_api_key", "email_address",
           "email_app_password")


def load_config():
    p = os.path.join(ROOT, "config.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def models():
    c = load_config()
    names = [c.get("local_model") or "qwen3:14b", c.get("local_vision_model") or "qwen3-vl:8b",
             c.get("embed_model") or "nomic-embed-text", c.get("coding_model") or ""]
    print(" ".join(dict.fromkeys(n for n in names if n)))


# Only general settings are copied to the installer. Everything personal (names, company, e-mail,
# Telegram token and chat, technicians, helpdesk, jobs, finances, saved prompts, projects ...) starts blank.
KEEP = ("assistant_name", "mode", "ollama_url", "local_model", "fast_model", "fast_max_chars", "local_vision_model",
        "embed_model", "coding_model", "abilities_on", "brain_think", "brain_code", "brain_vision", "num_ctx",
        "temperature", "cloud_provider", "max_steps", "max_tool_output_chars", "auto_minimize_for_screen",
        "screen_action_delay", "permissions", "read_files", "write_files", "delete_files", "web", "computer_control",
        "run_commands", "install_apps", "email_read", "email_send", "app_default", "app_permissions", "auto_read")


def config(out):
    full = load_config()
    c = {k: full[k] for k in KEEP if k in full}
    for k in SECRETS:
        c.pop(k, None)
    c["allowed_folders"] = ["%USERPROFILE%"]          # the new user's own folders; change in Settings
    for k in ("user_name", "user_full_name", "user_role", "company_name", "user_location", "user_background"):
        c[k] = ""
    c["ollama_url"] = "http://localhost:11434"        # the bundled engine overrides this at start
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(c, open(out, "w", encoding="utf-8"), indent=2)
    print("default config written:", out, "- keys kept:", len(c))


def duckdb_ext(target):
    import duckdb
    os.makedirs(target, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET extension_directory='{target.replace(chr(92), '/')}'")
    con.execute("INSTALL excel")
    print("DuckDB Excel extension saved to", target)


def clean(app_dir):
    for name in ("config.json", "data", "logs", "screenshots", "recordings"):
        p = os.path.join(app_dir, name)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
        elif os.path.exists(p):
            os.remove(p)
    print("cleaned", app_dir)


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"models": lambda: models(), "config": lambda: config(sys.argv[2]),
     "duckdb": lambda: duckdb_ext(sys.argv[2]), "clean": lambda: clean(sys.argv[2])}[cmd]()
