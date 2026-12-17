"""Internet tools: search, read pages, download files."""
import os
import re
import webbrowser

import requests

from core.permissions import permissions
from tools.registry import tool

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"}


def search(query, max_results=8, news=False):
    from ddgs import DDGS
    with DDGS() as d:
        if news:
            return list(d.news(query, max_results=max_results))
        return list(d.text(query, max_results=max_results))


def page_text(url, max_chars=15000):
    r = requests.get(url, headers=UA, timeout=25)
    r.raise_for_status()
    ctype = r.headers.get("content-type", "")
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        import io
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(r.content))
        return "\n".join((p.extract_text() or "") for p in reader.pages)[:max_chars]
    html = r.text
    text = None
    try:
        import trafilatura
        text = trafilatura.extract(html, include_links=False, include_tables=True)
    except Exception:
        pass
    if not text:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        for t in soup(["script", "style", "nav", "footer", "header"]):
            t.decompose()
        text = re.sub(r"\n\s*\n+", "\n\n", soup.get_text("\n"))
    return text[:max_chars]


@tool("Search the internet. Returns titles, links and snippets.",
      {"query": ("string", "Search words"), "max_results": ("integer", "default 8"),
       "news": ("boolean", "true = latest news only")})
def web_search(query, max_results=8, news=False):
    permissions.require("web", f"Search: {query}")
    res = search(query, int(max_results or 8), bool(news))
    if not res:
        return "No results."
    out = []
    for i, r in enumerate(res, 1):
        out.append(f"{i}. {r.get('title')}\n   {r.get('href') or r.get('url')}\n   {r.get('body', '')[:300]}"
                   + (f"\n   date: {r.get('date')}" if r.get("date") else ""))
    return "\n".join(out)


@tool("Open a web page and read its main text (also works for online PDFs).",
      {"url": ("string", "http(s) link"), "max_chars": ("integer", "default 15000")})
def fetch_url(url, max_chars=15000):
    permissions.require("web", f"Read {url}")
    return page_text(url, int(max_chars or 15000))


@tool("Download a file from the internet into a folder.",
      {"url": ("string", "File link"), "save_to": ("string", "Full path to save, e.g. D:\\\\Downloads\\\\file.zip")})
def download_file(url, save_to):
    p = permissions.check_path(save_to)
    permissions.require("web", f"Download {url}")
    permissions.require("write_files", f"Save {save_to}")
    if p.lower().endswith((".exe", ".msi", ".msix", ".appx")):
        permissions.require("install_apps", f"Download installer {os.path.basename(p)} from {url}")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with requests.get(url, headers=UA, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = 0
        with open(p, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                total += len(chunk)
    return f"Downloaded {total / 1024 ** 2:.1f} MB to {save_to}"


@tool("Open a link in the default web browser (so you can then work in it with the screen tools).",
      {"url": ("string", "Link")})
def open_in_browser(url):
    permissions.require("web", f"Open {url}")
    webbrowser.open(url)
    return f"Opened {url} in browser. Wait 2-3 s, then take_screenshot to see it."
