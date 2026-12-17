"""
Direct control of Microsoft Excel, Word and Outlook (COM automation - fast and exact,
much more reliable than clicking). Every tool first checks your per-app permission
(Settings > Apps): EXCEL.EXE, WINWORD.EXE, OUTLOOK.EXE.
"""
import datetime
import re
import json
import os

from core.permissions import permissions
from core.runtime import runtime
from tools.registry import tool


def _app(progid, exe, summary):
    permissions.require_app(exe, summary)
    runtime.check_stop()
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()                 # tools run in the agent thread
    try:
        return win32com.client.GetActiveObject(progid)
    except Exception:
        return win32com.client.Dispatch(progid)


# ============================================================== EXCEL
def _excel(summary):
    xl = _app("Excel.Application", "excel.exe", summary)
    xl.Visible = True
    return xl


def _sheet(xl, path, sheet):
    if path:
        p = permissions.check_path(path)
        wb = next((w for w in xl.Workbooks if os.path.normcase(w.FullName) == os.path.normcase(p)), None)
        wb = wb or xl.Workbooks.Open(p)
    else:
        wb = xl.ActiveWorkbook or xl.Workbooks.Add()
    return wb, (wb.Worksheets(sheet) if sheet else wb.ActiveSheet)


@tool("Open an Excel workbook in the real Excel app (visible on screen).",
      {"path": ("string", "Full path of .xlsx/.xlsm/.csv (empty = new workbook)")})
def excel_open(path=""):
    xl = _excel(f"Open Excel {path}")
    wb, ws = _sheet(xl, path, "")
    return f"Excel: '{wb.Name}' open. Sheets: {[s.Name for s in wb.Worksheets]}. Active: {ws.Name}"


@tool("Read cells from Excel (the open workbook, or a file path). Returns rows as tab-separated text.",
      {"cell_range": ("string", "e.g. A1:F40, or 'used' for the whole used area (default)"),
       "sheet": ("string", "sheet name (default active)"),
       "path": ("string", "workbook path (default: active workbook)")})
def excel_read(cell_range="used", sheet="", path=""):
    xl = _excel(f"Read Excel {path} {sheet} {cell_range}")
    wb, ws = _sheet(xl, path, sheet)
    rng = ws.UsedRange if cell_range in ("", "used") else ws.Range(cell_range)
    vals = rng.Value
    if not isinstance(vals, tuple):
        vals = ((vals,),)
    rows = ["\t".join("" if v is None else str(v) for v in row) for row in vals[:500]]
    return f"{wb.Name} / {ws.Name} / {rng.Address} ({len(vals)} rows)\n" + "\n".join(rows)


@tool("Write values or formulas into Excel starting at a cell.",
      {"start_cell": ("string", "Top-left cell, e.g. A1"),
       "values": ("string", 'JSON 2D list, e.g. [["Name","Total"],["Ali",100],["Sara","=B2*2"]]'),
       "sheet": ("string", "sheet name (default active)"),
       "path": ("string", "workbook path (default: active workbook)")})
def excel_write(start_cell, values, sheet="", path=""):
    data = json.loads(values) if isinstance(values, str) else values
    if data and not isinstance(data[0], list):
        data = [data]
    xl = _excel(f"Write {len(data)} rows into Excel at {start_cell}")
    wb, ws = _sheet(xl, path, sheet)
    cols = max(len(r) for r in data)
    data = [list(r) + [""] * (cols - len(r)) for r in data]
    ws.Range(start_cell).Resize(len(data), cols).Formula = tuple(tuple(r) for r in data)
    return f"Wrote {len(data)}x{cols} cells into {wb.Name}/{ws.Name} at {start_cell}"


@tool("Run an Excel action: save, save_as, add_sheet, autofit, run_macro, close.",
      {"action": ("string", "save | save_as | add_sheet | autofit | run_macro | close"),
       "arg": ("string", "path for save_as, sheet name for add_sheet, macro name for run_macro")})
def excel_action(action, arg=""):
    xl = _excel(f"Excel {action} {arg}")
    wb = xl.ActiveWorkbook
    if wb is None:
        return "No workbook open."
    if action == "save":
        wb.Save()
    elif action == "save_as":
        p = permissions.check_path(arg)
        permissions.require("write_files", f"Save workbook as {arg}")
        wb.SaveAs(p)
    elif action == "add_sheet":
        ws = wb.Worksheets.Add()
        if arg:
            ws.Name = arg
    elif action == "autofit":
        wb.ActiveSheet.UsedRange.Columns.AutoFit()
    elif action == "run_macro":
        permissions.require("run_commands", f"Run Excel macro {arg}")
        xl.Run(arg)
    elif action == "close":
        wb.Close(SaveChanges=False)
    return f"Excel {action} done {arg}"


# ============================================================== WORD
def _word(summary):
    w = _app("Word.Application", "winword.exe", summary)
    w.Visible = True
    return w


@tool("Open a Word document in the real Word app (empty path = new document).",
      {"path": ("string", "Full .docx path")})
def word_open(path=""):
    w = _word(f"Open Word {path}")
    if path:
        doc = w.Documents.Open(permissions.check_path(path))
    else:
        doc = w.Documents.Add()
    return f"Word: '{doc.Name}' open ({doc.Paragraphs.Count} paragraphs)."


@tool("Read the text of the active Word document.",
      {"max_chars": ("integer", "default 20000")})
def word_read(max_chars=20000):
    w = _word("Read Word document")
    if w.Documents.Count == 0:
        return "No document open."
    doc = w.ActiveDocument
    return f"{doc.Name}:\n" + doc.Content.Text[: int(max_chars or 20000)]


@tool("Add text to the active Word document (end or current cursor). Lines starting with '# ' become headings.",
      {"text": ("string", "Text to insert"), "where": ("string", "end (default) | cursor")})
def word_write(text, where="end"):
    w = _word(f"Write into Word: {text[:200]}")
    doc = w.ActiveDocument if w.Documents.Count else w.Documents.Add()
    if where == "cursor":
        w.Selection.TypeText(text)
        return "Inserted at cursor."
    for line in text.splitlines():
        rng = doc.Content
        rng.InsertParagraphAfter()
        p = doc.Paragraphs(doc.Paragraphs.Count)
        level = len(line) - len(line.lstrip("#"))
        p.Range.Text = line[level:].strip() if level else line
        is_head = 0 < level <= 3 and line[level:level + 1] == " "
        p.Style = doc.Styles(-1 - level) if is_head else doc.Styles(-1)   # built-in Heading 1-3 / Normal (any language)
    return f"Added {len(text.splitlines())} lines to {doc.Name}."


@tool("Save the active Word document (optionally as a new file, .docx or .pdf).",
      {"path": ("string", "Optional new path (.docx or .pdf)")})
def word_save(path=""):
    w = _word(f"Save Word document {path}")
    doc = w.ActiveDocument
    if not path:
        doc.Save()
        return f"Saved {doc.FullName}"
    p = permissions.check_path(path)
    permissions.require("write_files", f"Save document as {path}")
    doc.SaveAs2(p, FileFormat=17 if p.lower().endswith(".pdf") else 16)
    return f"Saved as {path}"


# ============================================================== OUTLOOK
def _outlook(summary):
    return _app("Outlook.Application", "outlook.exe", summary)


def _plain_dt(t):
    return datetime.datetime(t.year, t.month, t.day, t.hour, t.minute)


@tool("List emails in the Outlook desktop app (Inbox or another folder).",
      {"days": ("integer", "last N days (default 7)"), "max_results": ("integer", "default 25"),
       "unread_only": ("boolean", "only unread"), "folder": ("string", "inbox | sent | or a folder name")})
def outlook_inbox(days=7, max_results=25, unread_only=False, folder="inbox"):
    permissions.require("email_read", f"Read Outlook {folder}, last {days} days")
    ol = _outlook("Read Outlook mail")
    ns = ol.GetNamespace("MAPI")
    f = {"inbox": 6, "sent": 5, "drafts": 16}.get((folder or "inbox").lower())
    box = ns.GetDefaultFolder(f) if f else next((x for x in ns.GetDefaultFolder(6).Parent.Folders
                                                  if x.Name.lower() == folder.lower()), ns.GetDefaultFolder(6))
    items = box.Items
    items.Sort("[ReceivedTime]", True)
    cutoff = datetime.datetime.now() - datetime.timedelta(days=int(days or 7))
    out = []
    for it in items:
        try:
            if it.Class != 43:                       # 43 = mail item
                continue
            t = _plain_dt(it.ReceivedTime)
            if t < cutoff:
                break
            if unread_only and not it.UnRead:
                continue
            out.append(f"id {it.EntryID[-24:]} | {t:%d %b %H:%M} | {'[UNREAD] ' if it.UnRead else ''}"
                       f"{it.SenderName}\n   Subject: {it.Subject}\n   {it.Body[:160].strip()}")
            if len(out) >= int(max_results or 25):
                break
        except Exception:
            continue
    return f"{len(out)} Outlook emails:\n" + "\n".join(out) if out else "No emails found."


@tool("Open one Outlook email fully by the id from outlook_inbox.",
      {"email_id": ("string", "id from outlook_inbox"), "folder": ("string", "inbox | sent")})
def outlook_reply_draft(email_id, body, folder="inbox"):
    """Open a REPLY draft in Outlook for the given inbox email (never sends; Rehan presses Send)."""
    ol = _outlook("Open an Outlook reply draft")
    ns = ol.GetNamespace("MAPI")
    box = ns.GetDefaultFolder({"sent": 5}.get(folder, 6))
    for it in box.Items:
        try:
            if it.EntryID.endswith(email_id):
                r = it.Reply()
                r.Body = (body or "") + "\n\n" + (r.Body or "")
                r.Display()
                return "Reply draft opened in Outlook."
        except Exception:
            continue
    return "Email not found in Outlook."


def outlook_read(email_id, folder="inbox"):
    permissions.require("email_read", f"Open Outlook email {email_id}")
    ol = _outlook("Read Outlook mail")
    ns = ol.GetNamespace("MAPI")
    box = ns.GetDefaultFolder({"sent": 5}.get(folder, 6))
    for it in box.Items:
        try:
            if it.EntryID.endswith(email_id):
                atts = [it.Attachments.Item(i + 1).FileName for i in range(it.Attachments.Count)]
                return (f"From: {it.SenderName} <{it.SenderEmailAddress}>\nTo: {it.To}\nDate: {it.ReceivedTime}\n"
                        f"Subject: {it.Subject}\n" + (f"Attachments: {', '.join(atts)}\n" if atts else "")
                        + "\n" + it.Body[:10000])
        except Exception:
            continue
    return "Email not found."


@tool("Write an email in Outlook. By default it opens the draft on screen for Rehan to check and press Send himself. "
      "send_now=true sends directly (always asks permission).",
      {"to": ("string", "recipients"), "subject": ("string", ""), "body": ("string", ""),
       "attachment": ("string", "optional file path"), "send_now": ("boolean", "default false")})
def _emails_in(s):
    """Pull clean e-mail addresses out of a string that may also contain a name,
    angle brackets or 'mailto:' (e.g. "Ali Khan <ali@example.com>")."""
    return re.findall(r"[\w.+%'-]+@[\w.-]+\.[A-Za-z]{2,}", s or "")


def outlook_send(to, subject, body, attachment="", send_now=False, cc=""):
    ol = _outlook(f"Write Outlook email to {to}")
    mail = ol.CreateItem(0)
    mail.Subject, mail.Body = subject, body
    addrs = _emails_in(to)
    for a in addrs:
        rcp = mail.Recipients.Add(a)       # add the clean SMTP address, not the display name
        rcp.Type = 1                       # olTo
    if not addrs:
        mail.To = to                       # no address found - leave it to Outlook
    cc_addrs = _emails_in(cc)              # copy to these (e.g. the IT manager himself)
    for a in cc_addrs:
        if a.lower() in [x.lower() for x in addrs]:
            continue                       # already a To recipient, don't duplicate
        rcp = mail.Recipients.Add(a)
        rcp.Type = 2                       # olCC
    if addrs or cc_addrs:
        try:
            mail.Recipients.ResolveAll()   # match to the address book where possible
        except Exception:
            pass
    shown = ", ".join(addrs) or to
    if cc_addrs:
        shown += "  (cc: " + ", ".join(cc_addrs) + ")"
    if attachment:
        mail.Attachments.Add(permissions.check_path(attachment))
    if send_now:
        permissions.require("email_send", f"SEND via Outlook\nTo: {shown}\nSubject: {subject}\n\n{body}")
        mail.Send()
        return f"Sent to {shown}."
    mail.Display()
    return "Draft opened in Outlook for Rehan to review and send."
