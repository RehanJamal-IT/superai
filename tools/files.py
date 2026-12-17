"""File tools - sandboxed to allowed folders (Settings > Folders)."""
import datetime
import fnmatch
import os
import shutil

from core.permissions import permissions
from tools.registry import tool

TEXT_EXT = {".txt", ".md", ".py", ".js", ".ts", ".json", ".csv", ".tsv", ".log", ".xml", ".html", ".htm",
            ".css", ".ini", ".cfg", ".yaml", ".yml", ".bat", ".ps1", ".sql", ".java", ".c", ".cpp", ".h",
            ".cs", ".go", ".rs", ".php", ".rb", ".sh", ".toml", ".mq5", ".mqh", ".mq4", ".env", ".conf"}


def _size(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f}{u}"
        n /= 1024
    return f"{n:.1f}PB"


def extract_text(path, offset=0, max_chars=20000):
    """Return text of any supported document. offset/max_chars in characters."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(path)
        text, pages = "", len(reader.pages)
        for i, page in enumerate(reader.pages):
            text += f"\n--- page {i + 1}/{pages} ---\n" + (page.extract_text() or "")
            if len(text) > offset + max_chars:
                break
        return text[offset:offset + max_chars]
    if ext == ".docx":
        import docx
        d = docx.Document(path)
        text = "\n".join(p.text for p in d.paragraphs)
        for t in d.tables:
            for row in t.rows:
                text += "\n" + " | ".join(c.text for c in row.cells)
        return text[offset:offset + max_chars]
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        out = []
        for ws in wb.worksheets:
            out.append(f"=== sheet: {ws.title} ===")
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                out.append(" | ".join("" if v is None else str(v) for v in row))
                if sum(len(x) for x in out) > offset + max_chars:
                    break
        return "\n".join(out)[offset:offset + max_chars]
    if ext == ".pptx":
        from pptx import Presentation
        prs = Presentation(path)
        out = []
        for i, s in enumerate(prs.slides):
            out.append(f"--- slide {i + 1} ---")
            for sh in s.shapes:
                if sh.has_text_frame:
                    out.append(sh.text_frame.text)
        return "\n".join(out)[offset:offset + max_chars]
    # plain text - stream so huge files are fine
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        if offset:
            f.seek(0)
            skipped = 0
            while skipped < offset:
                chunk = f.read(min(1_000_000, offset - skipped))
                if not chunk:
                    break
                skipped += len(chunk)
        return f.read(max_chars)


@tool("List files and folders in a directory.",
      {"path": ("string", "Folder path, e.g. D:\\\\Projects"),
       "pattern": ("string", "Optional filter like *.pdf")})
def list_dir(path, pattern="*"):
    p = permissions.check_path(path)
    permissions.require("read_files", f"List {path}")
    rows = []
    for name in sorted(os.listdir(p)):
        if not fnmatch.fnmatch(name.lower(), (pattern or "*").lower()):
            continue
        full = os.path.join(p, name)
        try:
            st = os.stat(full)
            kind = "DIR " if os.path.isdir(full) else "FILE"
            mod = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
            rows.append(f"{kind} {name}  {'' if kind == 'DIR ' else _size(st.st_size)}  {mod}")
        except OSError:
            rows.append(f"???? {name}")
        if len(rows) >= 500:
            rows.append("... (more than 500 entries, use a pattern)")
            break
    return "\n".join(rows) or "(empty)"


@tool("Read a file (txt, code, csv, pdf, docx, xlsx, pptx...). For big files use offset to read the next part.",
      {"path": ("string", "Full file path"),
       "offset": ("integer", "Start at this character (default 0)"),
       "max_chars": ("integer", "How many characters (default 20000)")})
def read_file(path, offset=0, max_chars=20000):
    p = permissions.check_path(path)
    permissions.require("read_files", f"Read {path}")
    size = os.path.getsize(p)
    text = extract_text(p, int(offset or 0), int(max_chars or 20000))
    head = f"[{path} - {_size(size)}; showing chars {offset}..{int(offset or 0) + len(text)}]\n"
    return head + text


@tool("Create or overwrite a text file (code, notes, csv, html...). Use mode 'append' to add to the end.",
      {"path": ("string", "Full file path"), "content": ("string", "Text to write"),
       "mode": ("string", "'write' (default) or 'append'")})
def write_file(path, content, mode="write"):
    p = permissions.check_path(path)
    permissions.require("write_files", f"Write {path}")
    from tools.coding import _protect_self
    _protect_self(p)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a" if mode == "append" else "w", encoding="utf-8") as f:
        f.write(content)
    return f"Saved {len(content)} chars to {path}"


@tool("Create a Word (.docx) document from plain text / simple markdown (# headings, - bullets).",
      {"path": ("string", "Output .docx path"), "content": ("string", "Document text")})
def write_docx(path, content):
    p = permissions.check_path(path)
    permissions.require("write_files", f"Write {path}")
    import docx
    d = docx.Document()
    for line in content.splitlines():
        s = line.strip()
        if s.startswith("### "):
            d.add_heading(s[4:], 3)
        elif s.startswith("## "):
            d.add_heading(s[3:], 2)
        elif s.startswith("# "):
            d.add_heading(s[2:], 1)
        elif s.startswith(("- ", "* ")):
            d.add_paragraph(s[2:], style="List Bullet")
        else:
            d.add_paragraph(line)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    d.save(p)
    return f"Word document saved: {path}"


@tool("Search for files by name pattern and/or by text inside them (recursive).",
      {"folder": ("string", "Folder to search"),
       "name_pattern": ("string", "e.g. *.xlsx or *invoice* (default *)"),
       "contains": ("string", "Optional text that must be inside the file (text files only)"),
       "max_results": ("integer", "default 100")})
def search_files(folder, name_pattern="*", contains="", max_results=100):
    root = permissions.check_path(folder)
    permissions.require("read_files", f"Search {folder}")
    from core.runtime import runtime
    results, needle = [], (contains or "").lower()
    for dirpath, dirnames, filenames in os.walk(root):
        runtime.check_stop()
        dirnames[:] = [d for d in dirnames if not d.startswith(("$", ".")) and d != "System Volume Information"]
        for fn in filenames:
            if not fnmatch.fnmatch(fn.lower(), (name_pattern or "*").lower()):
                continue
            full = os.path.join(dirpath, fn)
            if needle:
                if os.path.splitext(fn)[1].lower() not in TEXT_EXT:
                    continue
                try:
                    found = False
                    with open(full, "r", encoding="utf-8", errors="ignore") as f:
                        for i, line in enumerate(f):
                            if needle in line.lower():
                                results.append(f"{full}:{i + 1}: {line.strip()[:200]}")
                                found = True
                                break
                    if not found:
                        continue
                except OSError:
                    continue
            else:
                try:
                    results.append(f"{full}  ({_size(os.path.getsize(full))})")
                except OSError:
                    results.append(full)
            if len(results) >= int(max_results or 100):
                return "\n".join(results) + "\n... (limit reached)"
    return "\n".join(results) or "No matches."


@tool("Get size, dates and type of a file or folder (folder size is calculated).",
      {"path": ("string", "Path")})
def file_info(path):
    p = permissions.check_path(path)
    permissions.require("read_files", f"Info {path}")
    st = os.stat(p)
    info = {"path": path, "is_dir": os.path.isdir(p),
            "modified": datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "created": datetime.datetime.fromtimestamp(st.st_ctime).isoformat(timespec="seconds")}
    if os.path.isdir(p):
        total, count = 0, 0
        for dp, _, fns in os.walk(p):
            for fn in fns:
                try:
                    total += os.path.getsize(os.path.join(dp, fn))
                    count += 1
                except OSError:
                    pass
        info.update(size=_size(total), files=count)
    else:
        info["size"] = _size(st.st_size)
    return str(info)


@tool("Copy or move a file/folder.",
      {"source": ("string", "Source path"), "destination": ("string", "Destination path"),
       "move": ("boolean", "true = move, false = copy")})
def copy_move(source, destination, move=False):
    s = permissions.check_path(source)
    d = permissions.check_path(destination)
    permissions.require("write_files", f"{'Move' if move else 'Copy'} {source} -> {destination}")
    if move:
        permissions.require("delete_files", f"Move (removes original) {source}")
        shutil.move(s, d)
    elif os.path.isdir(s):
        shutil.copytree(s, d, dirs_exist_ok=True)
    else:
        os.makedirs(os.path.dirname(d) or ".", exist_ok=True)
        shutil.copy2(s, d)
    return f"{'Moved' if move else 'Copied'} {source} -> {destination}"


@tool("Make a new folder.", {"path": ("string", "Folder path")})
def make_folder(path):
    p = permissions.check_path(path)
    permissions.require("write_files", f"Create folder {path}")
    os.makedirs(p, exist_ok=True)
    return f"Folder ready: {path}"


@tool("Delete a file or folder (goes to the Recycle Bin, so it can be restored).",
      {"path": ("string", "Path to delete")})
def delete_path(path):
    p = permissions.check_path(path)
    permissions.require("delete_files", f"Delete (to Recycle Bin) {path}")
    from send2trash import send2trash
    send2trash(p)
    return f"Moved to Recycle Bin: {path}"
