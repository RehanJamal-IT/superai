"""SuperAI configuration - stored as config.json next to the app."""
import json
import os
import sys
import copy
import threading

if getattr(sys, "frozen", False):          # running as SuperAI.exe
    ROOT = os.path.dirname(sys.executable)
else:
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_DIR = os.path.join(ROOT, "data")
RECORDINGS_DIR = os.path.join(ROOT, "recordings")
SCREENSHOTS_DIR = os.path.join(ROOT, "screenshots")
LOGS_DIR = os.path.join(ROOT, "logs")
CONFIG_PATH = os.path.join(ROOT, "config.json")

for _d in (DATA_DIR, RECORDINGS_DIR, SCREENSHOTS_DIR, LOGS_DIR):
    os.makedirs(_d, exist_ok=True)

DEFAULTS = {
    "assistant_name": "SuperAI",
    "user_name": "",                 # filled in by the user in Settings
    "user_full_name": "",
    "user_role": "",                 # e.g. "IT Manager"
    "company_name": "",
    "user_location": "",             # e.g. "Dubai, UAE"
    "user_background": "",           # optional: anything the AI should always know about you

    # ---------- Brain ----------
    # mode: "local"  = only your GPU models
    #       "auto"   = local first, calls cloud expert (Claude/GPT/Gemini) only when really needed
    #       "cloud"  = always cloud
    "mode": "auto",
    "ollama_url": "http://localhost:11434",
    "local_model": "qwen3:14b",          # main thinking model (fits 16GB RTX 5070 Ti)
    "fast_model": "qwen3:8b",             # FAST brain for short, simple requests (ollama pull qwen3:8b). "" = off
    "fast_max_chars": 200,                # requests longer than this go to the main brain
    "local_vision_model": "qwen3-vl:8b",  # eyes: understands screenshots
    "embed_model": "nomic-embed-text",    # memory search
    "coding_model": "",                   # optional, e.g. "qwen3-coder:30b" (ollama pull qwen3-coder:30b)
    "abilities_on": True,                 # AIBrain abilities: think / code / vision (core/abilities.py)
    "brain_think": "aibrain-think",       # deep reasoning (thinking ON)
    "brain_code": "aibrain-code",         # coding
    "brain_vision": "aibrain-vision",     # eyes
    "num_ctx": 32768,                     # context window for local model
    "temperature": 0.4,

    "cloud_provider": "anthropic",        # anthropic | openai | gemini | custom
    "anthropic_api_key": "",
    "anthropic_model": "claude-sonnet-4-5",
    "openai_api_key": "",
    "openai_model": "gpt-5",
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-pro",
    "custom_base_url": "",                # any OpenAI-compatible API (DeepSeek, Groq, LM Studio...)
    "custom_api_key": "",
    "custom_model": "",

    # ---------- Markets ----------
    "market_watch": True,                 # collect market news in the background
    "market_symbols": {},                 # extra symbols, e.g. {"USDJPY": {"mt5": ["USDJPY"], "yf": "JPY=X", "name": "USD/JPY", "ccy": ["USD","JPY"], "kw": ["yen","boj"]}}
    "market_feeds": [],                   # empty = built-in list (Bloomberg, FXStreet, ForexLive, Investing.com ...)

    # ---------- Agent ----------
    "max_steps": 40,
    "max_tool_output_chars": 12000,
    "auto_minimize_for_screen": True,     # hide SuperAI window while it works on your screen
    "screen_action_delay": 0.6,           # seconds to wait after each click/type

    # ---------- Email (Gmail via IMAP + Google App Password) ----------
    "email_address": "",
    "email_app_password": "",             # 16-letter App Password from myaccount.google.com/apppasswords
    "imap_host": "imap.gmail.com",
    "smtp_host": "smtp.gmail.com",

    # ---------- Permissions ----------
    # Folders the AI may touch. Anything outside is blocked.
    "allowed_folders": [os.path.expanduser("~")],
    # allow = do it, ask = popup asks you, deny = never
    "permissions": {
        "read_files": "allow",
        "write_files": "allow",
        "delete_files": "ask",            # deletes go to Recycle Bin
        "web": "allow",
        "computer_control": "allow",      # mouse / keyboard / screenshots
        "run_commands": "ask",
        "install_apps": "ask",            # you asked: installs always need your OK
        "email_read": "ask",              # asks you every time before opening your mailbox
        "email_send": "ask",              # sending mail ALWAYS asks (cannot be set to allow)
    },
    # Per-application permission for mouse/keyboard/Office control.
    # allow = free use | ask = popup first time (then "this session" or "always") |
    # ask_each = popup before EVERY action (trading apps) | deny = never
    "app_default": "ask",
    "app_permissions": {
        "explorer.exe": "allow",                   # desktop, taskbar, file explorer
        "searchhost.exe": "allow",                 # Start menu search
        "startmenuexperiencehost.exe": "allow",
        "shellexperiencehost.exe": "allow",
        "terminal64.exe": "ask_each",              # MetaTrader 5 / Pepperstone MT5 - real money
        "terminal.exe": "ask_each",                # MetaTrader 4
        "ctrader.exe": "ask_each",                 # Pepperstone cTrader
        "tradingview.exe": "ask_each",
    },

    # ---------- Claude-like features ----------
    "writing_style": "Default",      # response style preset (see ui/extras.py STYLES)
    "custom_instructions": "",       # free-text: how SuperAI should always answer you
    "saved_prompts": [],             # [{title, text}] - your prompt library
    "projects": [],                  # [{name, instructions}] - like Claude Projects
    "active_project": "",            # current project name ("" = none)

    # ---------- Auto-Trade (MT5 / Pepperstone) - OFF by default, DEMO-only by default ----------
    "autotrade_enabled": False,
    "autotrade_demo_only": True,
    "autotrade_risk_pct": 0.5,
    "autotrade_max_daily_loss_pct": 3.0,
    "autotrade_max_open": 2,
    "autotrade_min_prob": 65,
    "autotrade_symbols": ["EURUSD", "XAUUSD"],
    "autotrade_every_min": 15,
    "voice_model": "small",   # speech-to-text model (tiny/base/small/medium)
    "voice_device": "cpu",    # cpu (reliable) or cuda (needs NVIDIA cuBLAS/cuDNN)
    "llm_think": False,       # False = fast replies (no hidden reasoning). True = deeper but slower
    "espeak_path": "",        # optional full path to espeak-ng.exe (for Urdu voice)
    "voice_urdu_speed": 150,
    "voice_urdu_online": "ur-PK-UzmaNeural",  # natural Urdu voice when online (edge-tts)

    # ---------- Connectors: apps SuperAI can open & operate for you ----------
    # each: {name, open (app name / path / URL), hint (what it is for), enabled}
    "connectors": [
        {"name": "WhatsApp",        "open": "WhatsApp",        "hint": "send and read WhatsApp messages", "enabled": True},
        {"name": "Microsoft Teams", "open": "Teams",           "hint": "Teams chat, calls, channels", "enabled": True},
        {"name": "Outlook",         "open": "Outlook",         "hint": "e-mail and calendar", "enabled": True},
        {"name": "Google Chrome",   "open": "Chrome",          "hint": "web browser (Gmail, portals, any website)", "enabled": True},
        {"name": "Excel",           "open": "Excel",           "hint": "spreadsheets", "enabled": True},
        {"name": "Word",            "open": "Word",            "hint": "documents", "enabled": True},
        {"name": "File Explorer",   "open": "explorer",        "hint": "browse files and folders", "enabled": True},
        {"name": "Settings",        "open": "Settings",        "hint": "Windows settings", "enabled": True},
        {"name": "Calculator",      "open": "Calculator",      "hint": "quick calculations", "enabled": True},
        {"name": "MetaTrader 5",    "open": "MetaTrader 5",    "hint": "forex trading platform", "enabled": False},
    ],
}


class Config:
    _lock = threading.Lock()

    def __init__(self):
        self.data = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self):
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                for k, v in saved.items():
                    if isinstance(v, dict) and isinstance(self.data.get(k), dict) and k != "app_permissions":
                        self.data[k].update(v)
                    else:
                        self.data[k] = v
            except Exception as e:  # corrupt config -> keep defaults
                print("Config load error:", e)
        # installs can never be set to silent allow
        for always_ask in ("install_apps", "email_send"):
            if self.data["permissions"].get(always_ask) == "allow":
                self.data["permissions"][always_ask] = "ask"
        self.save()

    def save(self):
        with self._lock:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def __getitem__(self, key):
        return self.data[key]


config = Config()
