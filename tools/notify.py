"""
PHONE NOTIFICATIONS through your own Telegram bot (free).

Setup (2 minutes, once): in Telegram open @BotFather -> /newbot -> copy the token -> SuperAI > IT window >
Connections > Telegram: paste the token -> send any message to your new bot -> press "Find my chat".
After that SuperAI sends you: price alerts, "trade plan READY", high-impact news warnings, overdue helpdesk
tickets, good new jobs and the weekly trading journal. Only YOU receive them (your own bot, your own chat).
"""
import threading
import time

import requests

from core.config import config
from tools.registry import tool

_recent = {}
_lock = threading.Lock()


def configured():
    return bool(config.get("telegram_token") and config.get("telegram_chat_id"))


def _api(method, **params):
    token = config.get("telegram_token", "")
    if not token:
        raise RuntimeError("Telegram is not set up (IT window > Connections > Telegram).")
    r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=params, timeout=20)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Telegram: {j.get('description', r.text[:200])}")
    return j["result"]


def find_chat_id():
    """After you sent any message to your bot: read your chat id and save it."""
    ups = _api("getUpdates")
    for u in reversed(ups):
        msg = u.get("message") or u.get("edited_message") or {}
        chat = msg.get("chat") or {}
        if chat.get("id"):
            config.set("telegram_chat_id", str(chat["id"]))
            return chat["id"], (chat.get("first_name") or chat.get("username") or "")
    raise RuntimeError("No message found - open your bot in Telegram, press Start / send 'hi', then try again.")


def send(text, wait=False):
    """Send to your phone (silently does nothing if Telegram is not set up). Same text max once per 10 min."""
    if not configured() or not config.get("telegram_enabled", True):
        return False
    key = text.strip()[:200]
    with _lock:
        if time.time() - _recent.get(key, 0) < 600:
            return False
        _recent[key] = time.time()

    def go():
        try:
            for i in range(0, len(text), 3900):
                _api("sendMessage", chat_id=config.get("telegram_chat_id"), text=text[i:i + 3900],
                     disable_web_page_preview="true")
        except Exception:
            pass
    if wait:
        go()
    else:
        threading.Thread(target=go, daemon=True).start()
    return True


def send_chat(chat_id, text):
    """Message to another Telegram chat (e.g. a technician who pressed START in the bot). Never raises."""
    if not chat_id or not config.get("telegram_token"):
        return False

    def go():
        try:
            _api("sendMessage", chat_id=chat_id, text=text[:3900], disable_web_page_preview="true")
        except Exception:
            pass
    threading.Thread(target=go, daemon=True).start()
    return True


@tool("Send a message to Rehan's PHONE (his own Telegram bot) - e.g. a summary he wants to read later.",
      {"text": ("string", "message text")}, required=["text"])
def send_to_phone(text):
    if not configured():
        return "Telegram is not set up yet (IT window > Connections > Telegram)."
    _recent.pop(text.strip()[:200], None)
    send(text, wait=True)
    return "Sent to your phone (Telegram)."
