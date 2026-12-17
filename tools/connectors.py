"""
Connectors - apps/services SuperAI can open and operate to do your work
(WhatsApp, Teams, Chrome, Excel, ...). The list lives in config ("connectors")
and is managed from SuperAI > 🔌 Connectors.

After opening a connector, SuperAI uses the screen/mouse/keyboard tools
(read_screen, click, type_text, press_key) to actually do the task.
"""
import time
import webbrowser
import difflib

from core.config import config
from tools.registry import tool


def _all():
    return config.get("connectors") or []


def _enabled():
    return [c for c in _all() if c.get("enabled", True)]


def _find(name):
    cons = _all()
    names = {c.get("name", ""): c for c in cons}
    for n, c in names.items():
        if name.lower() == n.lower() or name.lower() in n.lower():
            return c
    m = difflib.get_close_matches(name, list(names), n=1, cutoff=0.4)
    return names[m[0]] if m else None


def _screen():
    try:
        from tools.computer import read_screen
        return read_screen()
    except Exception:
        return ""


@tool("List the apps/services SuperAI is connected to and can open and use for you "
      "(WhatsApp, Teams, Chrome, Excel, ...). Check this before using one.")
def list_connectors():
    cons = _enabled()
    if not cons:
        return "No connectors are enabled. The user can add them in SuperAI > 🔌 Connectors."
    return "Connected apps you can open and operate:\n" + "\n".join(
        f"- {c['name']}: {c.get('hint', '')}" for c in cons)


@tool("Open a connected app/service by name so you can then operate it with the screen tools "
      "(read_screen, click, type_text, press_key). "
      "Example: use_connector('WhatsApp'), then read_screen to see it, then type the message.",
      {"name": ("string", "connector name, e.g. 'WhatsApp', 'Teams', 'Chrome', 'Excel'")})
def use_connector(name):
    c = _find(name)
    if not c:
        return f"No connector '{name}'. Available: {', '.join(x['name'] for x in _enabled()) or 'none'}."
    if not c.get("enabled", True):
        return f"Connector '{c['name']}' is turned off. The user can enable it in 🔌 Connectors."
    target = (c.get("open") or c["name"]).strip()
    hint = c.get("hint", "")
    if target.lower().startswith(("http://", "https://")):
        webbrowser.open(target)
        time.sleep(2.5)
        return f"Opened {c['name']} in the browser ({target}). {hint}\n\nScreen now:\n{_screen()}"
    # desktop app -> reuse the normal app launcher (handles permissions + Start-menu search)
    from tools import computer
    res = computer.open_app(target)
    return f"{res}\n\nConnector: {c['name']}. {hint}\nUse read_screen / click / type_text / press_key to do the task."


# ===================================================================== account connectors status
def _outlook_status():
    """(connected, account_email, how_to_fix) - does NOT launch Outlook."""
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        ol = win32com.client.GetActiveObject("Outlook.Application")   # only if Outlook is running
        ns = ol.GetNamespace("MAPI")
        acc = ""
        try:
            acc = ns.Accounts.Item(1).SmtpAddress
        except Exception:
            try:
                acc = ns.CurrentUser.Address
            except Exception:
                acc = ""
        return True, acc or "default account", ""
    except Exception:
        return False, "", "Open Outlook and sign in to your account"


def _gmail_status():
    em = (config.get("email_address") or "").strip()
    pw = (config.get("email_app_password") or "").strip()
    if em and pw:
        return True, em, ""
    return False, "", "Enter your Gmail + 16-letter App Password"


def _gdrive_status():
    em = (config.get("google_email") or "").strip()
    if em:
        return True, em, ""
    return False, "", "Sign in to Google (IT desk > Connections)"


def _m365_status():
    try:
        from tools import m365
        if m365.connected():
            return True, (config.get("m365_account") or "Microsoft 365 account"), ""
    except Exception:
        pass
    return False, "", "Sign in to Microsoft 365 (IT desk > Connections)"


def _telegram_status():
    tok = (config.get("telegram_token") or "").strip()
    chat = (config.get("telegram_chat_id") or "").strip()
    if tok and chat:
        return True, "chat " + chat, ""
    if tok:
        return False, "", "Open your bot, send 'hi', then 'Find my chat'"
    return False, "", "Add your Telegram bot token (IT desk > Connections)"


def account_connectors():
    """[(name, connected, account, how_to_fix)] for the Connectors window and the AI."""
    return [
        ("Outlook", *_outlook_status()),
        ("Gmail", *_gmail_status()),
        ("Google Drive", *_gdrive_status()),
        ("Microsoft 365", *_m365_status()),
        ("Telegram", *_telegram_status()),
    ]


@tool("Show which of Rehan's accounts are connected and with which e-mail/account "
      "(Outlook, Gmail, Google Drive, Microsoft 365, Telegram), and which need reconnecting.")
def connection_status():
    lines = []
    for name, ok, acc, how in account_connectors():
        if ok:
            lines.append(f"🟢 {name}: connected" + (f" as {acc}" if acc else ""))
        else:
            lines.append(f"🔴 {name}: not connected - {how}")
    return "\n".join(lines)
