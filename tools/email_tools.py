"""
Email tools - your own mailbox through IMAP/SMTP (Gmail, Outlook, any provider).
Gmail setup (one time): turn on 2-Step Verification, create an App Password at
https://myaccount.google.com/apppasswords and paste it in Settings > Email.
Your real Google password is never used or stored.
Reading asks your permission (Settings can change that); sending ALWAYS asks.
"""
import datetime
import email
import imaplib
import re
import smtplib
from email.header import decode_header, make_header
from email.mime.text import MIMEText
from email.utils import parseaddr, parsedate_to_datetime

from core.config import config
from core.permissions import permissions
from tools.registry import tool

NOT_SETUP = ("Email is not set up yet. Tell Rehan: open Settings > Email, enter the Gmail address and a Google "
             "App Password (create it at https://myaccount.google.com/apppasswords - needs 2-Step Verification). "
             "Alternative right now: open_in_browser('https://mail.google.com') and read the screen with take_screenshot.")


def _dec(v):
    if not v:
        return ""
    try:
        return str(make_header(decode_header(v)))
    except Exception:
        return str(v)


def _connect():
    if not config["email_address"] or not config["email_app_password"]:
        raise RuntimeError(NOT_SETUP)
    m = imaplib.IMAP4_SSL(config["imap_host"], 993)
    m.login(config["email_address"], config["email_app_password"].replace(" ", ""))
    return m


def _is_gmail():
    return "gmail" in config["imap_host"]


def _body_text(msg, limit=8000):
    plain, html = "", ""
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ctype = part.get_content_type()
        if part.get("Content-Disposition", "").startswith("attachment"):
            continue
        try:
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if ctype == "text/plain" and not plain:
            plain = text
        elif ctype == "text/html" and not html:
            html = text
    if not plain and html:
        from bs4 import BeautifulSoup
        plain = BeautifulSoup(html, "html.parser").get_text("\n")
    plain = re.sub(r"\n\s*\n+", "\n\n", plain).strip()
    return plain[:limit]


def _attachments(msg):
    names = []
    for part in msg.walk():
        fn = part.get_filename()
        if fn:
            names.append(_dec(fn))
    return names


@tool("Check Rehan's mailbox: list recent emails (from, subject, date, preview). "
      "Use this whenever he asks about his email / inbox / Gmail. Then judge which ones are important.",
      {"query": ("string", "Gmail search, e.g. 'is:unread', 'from:linkedin.com', 'job OR interview', "
                           "'category:primary' (default: category:primary)"),
       "days": ("integer", "Only emails from the last N days (default 7)"),
       "max_results": ("integer", "How many (default 25, max 100)"),
       "folder": ("string", "Mailbox folder (default INBOX)")})
def check_email(query="category:primary", days=7, max_results=25, folder="INBOX"):
    permissions.require("email_read", f"Read your mailbox {config['email_address'] or ''}\nSearch: {query}, last {days} days")
    m = _connect()
    try:
        m.select(f'"{folder}"' if " " in folder else folder, readonly=True)   # readonly = nothing marked as read
        days = int(days or 7)
        if _is_gmail():
            q = f"{(query or '').replace(chr(34), '')} newer_than:{days}d".strip()
            typ, data = m.uid("search", None, "X-GM-RAW", f'"{q}"')
        else:
            since = (datetime.date.today() - datetime.timedelta(days=days)).strftime("%d-%b-%Y")
            typ, data = m.uid("search", None, "SINCE", since)
        uids = (data[0] or b"").split()
        note = ""
        if not uids and _is_gmail() and "category:" in (query or ""):      # Primary tab empty -> look in the whole inbox
            typ, data = m.uid("search", None, "X-GM-RAW", f'"in:inbox newer_than:{days}d"')
            uids = (data[0] or b"").split()
            note = f"(Primary tab was empty, so this is the whole inbox, last {days} days)\n"
        uids = uids[-min(int(max_results or 25), 100):][::-1]      # newest first
        if not uids:
            return f"No emails found for '{query}' in the last {days} days (inbox is really empty for this period; the connection itself works)."

        rows = []
        for uid in uids:
            typ, d = m.uid("fetch", uid, "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)] BODY.PEEK[TEXT]<0.600>)")
            header, preview, flags = b"", b"", ""
            for item in d:
                if isinstance(item, tuple):
                    meta = item[0].decode(errors="ignore")
                    flags += meta
                    if "HEADER" in meta:
                        header = item[1]
                    else:
                        preview = item[1]
                elif isinstance(item, bytes):
                    flags += item.decode(errors="ignore")
            h = email.message_from_bytes(header)
            name, addr = parseaddr(_dec(h.get("From")))
            try:
                date = parsedate_to_datetime(h.get("Date")).strftime("%d %b %H:%M")
            except Exception:
                date = h.get("Date", "")
            unread = "" if "\\Seen" in flags else "[UNREAD] "
            prev = re.sub(r"<[^>]+>|=\r?\n|\s+", " ", preview.decode("utf-8", errors="ignore"))[:160]
            rows.append(f"id {uid.decode()} | {date} | {unread}{name or addr} <{addr}>\n   Subject: {_dec(h.get('Subject'))}\n   {prev}")
        return note + f"{len(rows)} emails (newest first):\n" + "\n".join(rows)
    finally:
        try:
            m.logout()
        except Exception:
            pass


@tool("Open one email fully (text + attachment names) by its id from check_email.",
      {"email_id": ("string", "id from check_email"), "folder": ("string", "default INBOX")})
def read_email(email_id, folder="INBOX"):
    permissions.require("email_read", f"Open email id {email_id}")
    m = _connect()
    try:
        m.select(f'"{folder}"' if " " in folder else folder, readonly=True)
        typ, d = m.uid("fetch", str(email_id).encode(), "(BODY.PEEK[])")
        raw = next((i[1] for i in d if isinstance(i, tuple)), None)
        if not raw:
            return f"Email {email_id} not found."
        msg = email.message_from_bytes(raw)
        att = _attachments(msg)
        return (f"From: {_dec(msg.get('From'))}\nTo: {_dec(msg.get('To'))}\nDate: {msg.get('Date')}\n"
                f"Subject: {_dec(msg.get('Subject'))}\n"
                + (f"Attachments: {', '.join(att)}\n" if att else "") + "\n" + _body_text(msg))
    finally:
        try:
            m.logout()
        except Exception:
            pass


@tool("Send an email from Rehan's account. ALWAYS shows him the full email and asks permission first.",
      {"to": ("string", "Recipient address(es), comma separated"), "subject": ("string", "Subject"),
       "body": ("string", "Email text")})
def send_email(to, subject, body):
    if not config["email_address"] or not config["email_app_password"]:
        return NOT_SETUP
    permissions.require("email_send", f"SEND EMAIL\nFrom: {config['email_address']}\nTo: {to}\n"
                                      f"Subject: {subject}\n\n{body}")
    msg = MIMEText(body, "plain", "utf-8")
    msg["From"], msg["To"], msg["Subject"] = config["email_address"], to, subject
    with smtplib.SMTP_SSL(config["smtp_host"], 465, timeout=60) as s:
        s.login(config["email_address"], config["email_app_password"].replace(" ", ""))
        s.sendmail(config["email_address"], [a.strip() for a in to.split(",")], msg.as_string())
    return f"Email sent to {to}."
