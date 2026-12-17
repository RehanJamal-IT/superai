"""
PHONE -> LAPTOP SYNC through your Google Drive.

The SuperAI phone app backs up chats, memory notes and forex progress to your Google Drive
("SuperAI Backup/superai_backup.json"). This module downloads that backup on the laptop, so desktop SuperAI
can search your phone chats and learns the things you told the phone to remember.

One-time setup: in the same Google Cloud project as the phone app (SuperAI, superai-510509) create an OAuth client
of type "Desktop app", download its JSON and choose it in IT window > Connections > Phone sync, then "Sign in".
The login is stored only on this PC (data/google_token.json).
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import threading
import time
import urllib.parse
import webbrowser

import requests

from core.config import config, DATA_DIR
from core.runtime import runtime
from tools.registry import tool

TOKEN = os.path.join(DATA_DIR, "google_token.json")
PHONE_DIR = os.path.join(DATA_DIR, "phone")
SCOPE = "https://www.googleapis.com/auth/drive.file email"


def _client():
    path = config.get("google_client_file", "")
    if not path or not os.path.exists(path):          # new computer: the SuperAI client that comes with the app
        from core.config import ROOT
        import sys
        for p in (os.path.join(ROOT, "assets", "google_client.json"),
                  os.path.join(getattr(sys, "_MEIPASS", ROOT), "assets", "google_client.json"),   # installed SuperAI.exe
                  os.path.join(DATA_DIR, "google_desktop_client.json")):
            if os.path.exists(p):
                path = p
                break
    if not path or not os.path.exists(path):
        raise RuntimeError("Phone sync is not set up: choose the Google 'Desktop app' client JSON in "
                           "IT window > Connections > Phone sync (see the help text there).")
    with open(path, encoding="utf-8") as f:
        j = json.load(f)
    c = j.get("installed") or j.get("web") or j
    return c["client_id"], c.get("client_secret", "")


def login(timeout=300):
    """Opens the Google sign-in page in your browser and waits for your approval."""
    cid, secret = _client()
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    result = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result["code"] = (q.get("code") or [""])[0]
            result["error"] = (q.get("error") or [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>SuperAI: Google sign-in done - you can close this tab.</h2>".encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "code_challenge": challenge, "code_challenge_method": "S256"})
    webbrowser.open(url)
    srv.timeout = 5
    end = time.time() + timeout
    while not result and time.time() < end:
        srv.handle_request()
    srv.server_close()
    if not result.get("code"):
        raise RuntimeError(f"Google sign-in not finished ({result.get('error') or 'timeout'}).")
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": cid, "client_secret": secret, "code": result["code"], "code_verifier": verifier,
        "redirect_uri": redirect, "grant_type": "authorization_code"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Google token error: {r.text[:300]}")
    tok = r.json()
    tok["expires_at"] = time.time() + tok.get("expires_in", 3600) - 120
    with open(TOKEN, "w", encoding="utf-8") as f:
        json.dump(tok, f)
    info = requests.get("https://www.googleapis.com/oauth2/v3/userinfo",
                        headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=20).json()
    config.set("google_email", info.get("email", ""))
    return info.get("email", "")


def _token():
    if not os.path.exists(TOKEN):
        raise RuntimeError("Not signed in to Google yet (IT window > Connections > Phone sync > Sign in).")
    with open(TOKEN, encoding="utf-8") as f:
        tok = json.load(f)
    if time.time() < tok.get("expires_at", 0):
        return tok["access_token"]
    cid, secret = _client()
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": cid, "client_secret": secret, "refresh_token": tok["refresh_token"],
        "grant_type": "refresh_token"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError("Google login expired - sign in again.")
    new = r.json()
    tok.update(new)
    tok["expires_at"] = time.time() + new.get("expires_in", 3600) - 120
    with open(TOKEN, "w", encoding="utf-8") as f:
        json.dump(tok, f)
    return tok["access_token"]


def _find(q, token):
    r = requests.get("https://www.googleapis.com/drive/v3/files", headers={"Authorization": f"Bearer {token}"},
                     params={"q": q, "spaces": "drive", "fields": "files(id,name,modifiedTime)"}, timeout=30)
    r.raise_for_status()
    files = r.json().get("files", [])
    return files[0] if files else None


def sync():
    """Download the phone backup. Returns a short summary."""
    token = _token()
    folder = _find("name='SuperAI Backup' and mimeType='application/vnd.google-apps.folder' and trashed=false", token)
    if not folder:
        raise RuntimeError("No 'SuperAI Backup' folder visible. On the phone: Settings > Google Drive > Back up now. "
                           "(The laptop sign-in must use the same Google account and the same Google Cloud project.)")
    f = _find(f"name='superai_backup.json' and '{folder['id']}' in parents and trashed=false", token)
    if not f:
        raise RuntimeError("Backup file not found yet - make a backup on the phone first.")
    r = requests.get(f"https://www.googleapis.com/drive/v3/files/{f['id']}?alt=media",
                     headers={"Authorization": f"Bearer {token}"}, timeout=60)
    r.raise_for_status()
    backup = r.json()
    os.makedirs(PHONE_DIR, exist_ok=True)
    files = backup.get("files", {})
    for name, content in files.items():
        path = os.path.normpath(os.path.join(PHONE_DIR, name))
        if not path.startswith(os.path.normpath(PHONE_DIR)):
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)      # sessions/<id>.json = phone History chats
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
    chats = json.loads(files.get("chat.json", "[]") or "[]")
    notes = [n.get("n", "") for n in json.loads(files.get("notes.json", "[]") or "[]")]
    added = _import_notes(notes)
    n_hist = 0
    try:        # phone app chats -> laptop 🕘 History (source "android")
        from core import history
        n_hist = history.import_android(json.loads(files.get("sessions.json", "[]") or "[]"),
                                        {k: v for k, v in files.items() if k.startswith("sessions/")})
    except Exception:
        pass
    config.set("phone_last_sync", time.time())
    return (f"Phone backup from {f.get('modifiedTime', '?')}: {len(chats)} chat messages, {len(notes)} memory notes "
            f"({added} new ones saved into laptop memory), {n_hist} phone chats in 🕘 History.")


def _import_notes(notes):
    seen_file = os.path.join(PHONE_DIR, "_imported_notes.json")
    try:
        with open(seen_file, encoding="utf-8") as fh:
            seen = set(json.load(fh))
    except Exception:
        seen = set()
    added = 0
    from memory.db import memory
    for n in notes:
        if n and n not in seen:
            memory.add_knowledge("From my phone (remember)", n, source="phone app", embed=False)
            seen.add(n)
            added += 1
    with open(seen_file, "w", encoding="utf-8") as fh:
        json.dump(sorted(seen), fh)
    return added


def phone_chats():
    try:
        with open(os.path.join(PHONE_DIR, "chat.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return []


@tool("Download his PHONE SuperAI backup from Google Drive (chats + things he told the phone to remember).")
def phone_sync_now():
    return sync()


@tool("Search his PHONE chat history (after phone_sync_now).",
      {"query": ("string", "words to find (empty = last messages)"), "limit": ("integer", "default 20")})
def phone_chat_search(query="", limit=20):
    msgs = phone_chats()
    if not msgs:
        return "No phone chats on the laptop yet - run phone_sync_now first."
    q = (query or "").lower()
    hits = [m for m in msgs if not q or q in m.get("t", "").lower()]
    out = []
    for m in hits[-int(limit or 20):]:
        when = time.strftime("%d %b %H:%M", time.localtime(m.get("ts", 0) / 1000)) if m.get("ts") else ""
        out.append(f"{when} {'Me' if m.get('u') else 'SuperAI'}: {m.get('t', '')[:400]}")
    return "\n".join(out) or "Nothing found."
