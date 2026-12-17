"""
SITE EDITOR - after the customer said "yes, this design", Rehan edits the real website in his browser:
 - forms for every section (texts, items, pictures), add / remove / move sections and pages
 - live preview next to the forms (phone / tablet / desktop)
 - AI buttons: write this section from the business facts, improve the wording, translate, fill the whole site
 - colours, logo, WhatsApp number, contact-form address, pictures (upload or local AI picture)
 - every change is saved and the site is rebuilt; old versions can be restored (History tab)

Safety: the editor listens ONLY on 127.0.0.1 with a secret token in the address, nothing leaves the laptop except the
AI (local Ollama) - pictures by AI use the local SDXL model. The AI writes only from the facts Rehan types in the
"Business facts" box; names, prices, numbers, addresses, phones that are not in the facts are removed again (same
grounding rule as make_website).
"""
import base64
import io
import json
import os
import re
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from tools.registry import tool
except Exception:
    def tool(*a, **k):
        return lambda f: f

from tools import web_studio as W

_SRV = {"httpd": None, "thread": None, "token": "", "folder": "", "port": 0}
_LOCK = threading.RLock()
KEEP_KEYS = {"id", "image", "file", "logo", "url", "cta_link", "cta2_link", "more_link", "link", "slug", "type", "icon", "highlight", "show_map"}

AI_RULES = ("You edit ONE section of a website as JSON. Return ONLY the complete JSON object of that section, same structure, same keys, same 'type'. "
            "Write clear, specific, natural copy in the language asked. NEVER invent facts: no company names, clients, project names, prices, numbers, years, "
            "addresses, phone numbers, emails or certificates that are not in the FACTS. If the facts do not support an item, keep its existing text or leave it short and generic. "
            "Keep headlines short. No markdown.")


def _folder():
    return _SRV["folder"]


def _spec_path():
    return os.path.join(_folder(), "spec.json")


def _load():
    return json.load(open(_spec_path(), encoding="utf-8"))


def _imgs(folder):
    ctx = {}
    if os.path.exists(os.path.join(folder, "assets", "hero.jpg")):
        ctx["hero_img"] = "assets/hero.jpg"
    if os.path.exists(os.path.join(folder, "assets", "about.jpg")):
        ctx["about_img"] = "assets/about.jpg"
    return ctx


def _snapshot(note=""):
    d = os.path.join(_folder(), ".history")
    os.makedirs(d, exist_ok=True)
    name = time.strftime("%Y%m%d-%H%M%S") + ".json"
    try:
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            f.write(open(_spec_path(), encoding="utf-8").read())
        if note:
            open(os.path.join(d, name + ".note"), "w", encoding="utf-8").write(note)
        olds = sorted(x for x in os.listdir(d) if x.endswith(".json"))
        for x in olds[:-40]:
            for y in (x, x + ".note"):
                try:
                    os.remove(os.path.join(d, y))
                except Exception:
                    pass
    except Exception:
        pass


def _save(spec, snap=False):
    with _LOCK:
        if snap or time.time() - _SRV.get("last_snap", 0) > 300:
            if os.path.exists(_spec_path()):
                _snapshot()
                _SRV["last_snap"] = time.time()
        spec["draft"] = False
        _, problems = W.build_site(spec, _folder(), _imgs(_folder()))
        return problems


def _templates():
    from tools import web_design as D
    t = {}
    for kind in ("contractor", "tech", "restaurant", "clinic", "generic"):
        for s in D.sample_sections(kind, "Brand", 0) + D.sample_sections(kind, "Brand", 2):
            t.setdefault(s["type"], s)
    t.setdefault("text", {"type": "text", "title": "Title", "text": "Write your text here."})
    t.setdefault("stats", {"type": "stats", "items": [{"value": "0", "label": "Label"}]})
    t.setdefault("careers", {"type": "careers", "title": "Careers", "email": "", "items": [{"title": "Role", "text": "Short description"}]})
    t.setdefault("download", {"type": "download", "title": "Company profile", "subtitle": "", "file": ""})
    t.setdefault("video", {"type": "video", "title": "Video", "url": ""})
    t.setdefault("contact", {"type": "contact", "title": "Get in touch", "subtitle": ""})
    t.setdefault("pagehead", {"type": "pagehead", "crumb": "", "title": "Page title", "subtitle": ""})
    return t


# ----------------------------------------------------------------------------------------------- AI
def _facts(spec):
    return (str(spec.get("facts") or "") + "\nBrand: " + str(spec.get("brand") or "") + "\nWhat it is: " + str(spec.get("description") or "")).strip()


def _ai_section(spec, sec, mode, lang):
    facts = _facts(spec)
    if mode == "improve":
        task = "IMPROVE the wording: clearer, more persuasive, keep the same meaning and the same facts."
    elif mode == "translate":
        task = f"TRANSLATE all visible texts into {lang}. Keep names, numbers and links unchanged."
    else:
        task = ("FILL / REWRITE this section with real copy for this business, replacing any placeholder or sample text (like 'sample', 'goes here', 'Client name', 'Service one'). "
                "Use only the FACTS. If the facts give nothing for an item, delete that item instead of inventing it.")
    system = W.SYS + "\n" + AI_RULES
    user = f"FACTS (the only source of truth):\n{facts}\n\nLanguage: {lang or spec.get('lang') or 'en'}\nTASK: {task}\n\nSECTION JSON:\n{json.dumps(sec, ensure_ascii=False)}"
    new = W._ask(system, user)
    if not isinstance(new, dict) or new.get("type") != sec.get("type"):
        new = dict(new or {}) if isinstance(new, dict) else {}
        new["type"] = sec.get("type")
    for k in KEEP_KEYS:
        if k in sec and k != "type":
            new[k] = sec[k]
    mini = {"pages": [{"sections": [new]}]}
    brief = facts + " " + json.dumps(sec, ensure_ascii=False) + (" " + lang if lang else "")
    if mode == "translate":
        out = mini                                   # translation: nothing new is invented, do not strip
    else:
        out = W.sanitize(mini, brief)
    secs = out["pages"][0]["sections"]
    if not secs:
        return sec, "The AI had nothing safe to write here (needs facts), the section was kept as it was."
    return secs[0], ""


def _ai_site(spec):
    facts = _facts(spec)
    new = W._ask(W.SYS + "\nReturn ONLY JSON: {\"tagline\":\"<=8 words\",\"description\":\"<=155 chars meta description\"}. Use only the FACTS; never invent.",
                 f"FACTS:\n{facts}\nCurrent tagline: {spec.get('tagline')}\nCurrent description: {spec.get('description')}")
    return {"tagline": str(new.get("tagline") or spec.get("tagline") or "")[:90], "description": str(new.get("description") or spec.get("description") or "")[:160]}


# ----------------------------------------------------------------------------------------------- pictures
def _save_image(raw, target, filename):
    from PIL import Image
    im = Image.open(io.BytesIO(raw))
    alpha = im.mode in ("RGBA", "LA", "P") and target in ("logo",)
    im.thumbnail((1600, 1600) if target != "logo" else (600, 600))
    folder = _folder()
    if target in ("hero", "about"):
        rel = f"assets/{target}.jpg"
        alpha = False
    else:
        base = re.sub(r"[^A-Za-z0-9_-]", "_", os.path.splitext(os.path.basename(filename or "image"))[0])[:40] or "image"
        rel = f"assets/img/{base}_{int(time.time()) % 100000}." + ("png" if alpha else "jpg")
    path = os.path.join(folder, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if alpha:
        im.convert("RGBA").save(path, optimize=True)
    else:
        im.convert("RGB").save(path, quality=85, optimize=True)
    return rel


def _ai_image(prompt, target):
    from tools import image_gen as G
    if not G.local_ready():
        raise RuntimeError("The local picture model is not installed (run Install_ImageAI.bat).")
    stamp = int(time.time())
    tmp = os.path.join(_folder(), "assets", f"_ai_{stamp}.png")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    w, h, _ = G.SIZES["wide"]
    G._local_batch(G._enrich(prompt + ", no text, no logos"), w, h, [tmp], [stamp % 99999])
    raw = open(tmp, "rb").read()
    os.remove(tmp)
    return _save_image(raw, target, f"ai_{stamp}")


# ----------------------------------------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _host_ok(self):
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost")

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or ctype == "application/json" else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, "forbidden", "text/plain")
        tok = _SRV["token"]
        path = self.path.split("?")[0]
        if path == f"/e/{tok}":
            return self._send(200, UI.replace("__TOKEN__", tok), "text/html")
        pre = f"/s/{tok}/"
        if path.startswith(pre):
            rel = path[len(pre):] or "index.html"
            full = os.path.normpath(os.path.join(_folder(), rel.replace("/", os.sep)))
            if not full.startswith(os.path.normpath(_folder()) + os.sep) or ".history" in rel or not os.path.isfile(full):
                return self._send(404, "not found", "text/plain")
            ext = os.path.splitext(full)[1].lower()
            ct = {".html": "text/html", ".css": "text/css", ".js": "application/javascript", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                  ".svg": "image/svg+xml", ".webp": "image/webp", ".pdf": "application/pdf"}.get(ext, "application/octet-stream")
            return self._send(200, open(full, "rb").read(), ct)
        return self._send(404, "not found", "text/plain")

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-T") != _SRV["token"]:
            return self._send(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 40_000_000:
                return self._send(413, {"error": "too big"})
            data = json.loads(self.rfile.read(n) or b"{}")
            r = self._route(self.path.split("?")[0], data)
            self._send(200, r)
        except Exception as e:
            try:
                W_log = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
                os.makedirs(W_log, exist_ok=True)
                import traceback
                open(os.path.join(W_log, "site_editor.log"), "a", encoding="utf-8").write(time.strftime("%F %T ") + repr(e) + "\n" + traceback.format_exc() + "\n")
            except Exception:
                pass
            self._send(200, {"error": f"{type(e).__name__}: {str(e)[:300]}"})

    def _route(self, path, d):
        if path == "/api/spec":
            if "spec" in d:
                return {"ok": True, "problems": _save(d["spec"], bool(d.get("snap")))}
            return {"spec": _load(), "templates": _templates(), "folder": _folder(), "ai_image": _ai_ready()}
        if path == "/api/ai":
            spec = d.get("spec") or _load()
            mode = d.get("mode", "fill")
            lang = d.get("lang") or ""
            if mode == "site":
                return {"site": _ai_site(spec)}
            sec = spec["pages"][int(d["page"])]["sections"][int(d["index"])]
            new, note = _ai_section(spec, sec, mode, lang)
            return {"section": new, "note": note}
        if path == "/api/upload":
            raw = base64.b64decode(d["data"].split(",", 1)[-1])
            if len(raw) > 25_000_000:
                raise ValueError("picture is larger than 25 MB")
            return {"path": _save_image(raw, d.get("target") or "", d.get("name") or "")}
        if path == "/api/aiimage":
            return {"path": _ai_image(d["prompt"], d.get("target") or "")}
        if path == "/api/history":
            dd = os.path.join(_folder(), ".history")
            items = sorted((x for x in os.listdir(dd) if x.endswith(".json")), reverse=True) if os.path.isdir(dd) else []
            return {"items": [{"id": x, "note": (open(os.path.join(dd, x + ".note"), encoding="utf-8").read() if os.path.exists(os.path.join(dd, x + ".note")) else "")} for x in items[:30]]}
        if path == "/api/snapshot":
            _snapshot(d.get("note", ""))
            return {"ok": True}
        if path == "/api/restore":
            fn = os.path.basename(d["id"])
            src = os.path.join(_folder(), ".history", fn)
            if not fn.endswith(".json") or not os.path.isfile(src):
                raise ValueError("version not found")
            with _LOCK:
                _snapshot("before restore")
                spec = json.load(open(src, encoding="utf-8"))
                _save(spec, False)
            return {"spec": spec}
        if path == "/api/zip":
            return {"zip": W._zip(_folder())}
        if path == "/api/openfolder":
            try:
                os.startfile(_folder())
            except Exception:
                pass
            return {"ok": True}
        raise ValueError("unknown request")


def _ai_ready():
    try:
        from tools import image_gen as G
        return bool(G.local_ready())
    except Exception:
        return False


# ----------------------------------------------------------------------------------------------- tools
def _stop():
    h = _SRV.get("httpd")
    if h:
        try:
            h.shutdown()
            h.server_close()
        except Exception:
            pass
    _SRV.update(httpd=None, thread=None)


@tool("OPEN THE WEBSITE EDITOR in the browser for a site made by make_website / choose_design: forms for every text and picture, live preview, "
      "AI buttons that write or improve each section, colours, logo, WhatsApp, undo history. Use this after the customer approved a design, or when the user says "
      "'edit my website / fill the details / I want to change the text myself'.",
      {"name": ("string", "website folder name (as returned by make_website or choose_design)")})
def open_site_editor(name):
    folder = os.path.join(W.OUT, (name or "").strip())
    if not os.path.exists(os.path.join(folder, "spec.json")):
        have = [d for d in os.listdir(W.OUT) if os.path.exists(os.path.join(W.OUT, d, "spec.json"))] if os.path.isdir(W.OUT) else []
        return f"No website named '{name}'. Existing: {', '.join(have) or 'none'}."
    with _LOCK:
        _stop()
        _SRV.update(token=secrets.token_urlsafe(16), folder=folder, last_snap=0)
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        except Exception as e:
            return f"I could NOT start the editor: {type(e).__name__}: {str(e)[:200]}"
        httpd.daemon_threads = True
        _SRV["port"] = httpd.server_address[1]
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        _SRV.update(httpd=httpd, thread=th)
    url = f"http://127.0.0.1:{_SRV['port']}/e/{_SRV['token']}"
    try:
        webbrowser.open(url)
    except Exception:
        pass
    return (f"The editor for '{name}' is open in the browser ({url}). Tell Rehan: type the business facts in 'Site settings' first, then use the AI buttons; "
            "everything is saved automatically and the preview updates. The AI writes only from those facts. When finished say 'close editor'.")


@tool("CLOSE the website editor started by open_site_editor.", {})
def close_site_editor():
    if not _SRV.get("httpd"):
        return "The editor is not open."
    _stop()
    return "Editor closed. The website is saved in " + _folder()


# ----------------------------------------------------------------------------------------------- UI
UI = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Website editor</title>
<style>
:root{--bg:#0f1320;--p:#171d30;--p2:#1e2640;--b:#2a3454;--t:#e8ecf5;--m:#98a4bd;--a:#5b8cff;--ok:#31c48d;--bad:#ff6b6b}
*{box-sizing:border-box}body{margin:0;font:14px system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--t);height:100vh;display:flex;flex-direction:column}
header{display:flex;gap:10px;align-items:center;padding:8px 14px;background:var(--p);border-bottom:1px solid var(--b)}
header h1{font-size:15px;margin:0;flex:1}#st{color:var(--m);font-size:12px}
button,select{background:var(--p2);color:var(--t);border:1px solid var(--b);border-radius:8px;padding:6px 10px;font:inherit;cursor:pointer}button:hover{border-color:var(--a)}
button.pri{background:var(--a);border-color:var(--a);color:#fff}button.ai{border-color:#9b6bff;color:#d9c9ff}button:disabled{opacity:.5;cursor:wait}
main{flex:1;display:flex;min-height:0}#L{width:520px;min-width:360px;display:flex;flex-direction:column;border-right:1px solid var(--b)}
#tabs{display:flex;border-bottom:1px solid var(--b)}#tabs button{flex:1;border:0;border-radius:0;background:transparent;padding:10px}#tabs button.on{background:var(--p2);border-bottom:2px solid var(--a)}
#body{flex:1;overflow:auto;padding:12px}#R{flex:1;display:flex;flex-direction:column;min-width:0}
#bar{display:flex;gap:8px;padding:8px;align-items:center;background:var(--p);border-bottom:1px solid var(--b)}#fr{flex:1;display:flex;justify-content:center;background:#0a0d17;overflow:auto}
iframe{border:0;background:#fff;height:100%;width:100%}
.card{background:var(--p);border:1px solid var(--b);border-radius:10px;margin-bottom:10px}.card>.h{display:flex;gap:6px;align-items:center;padding:8px 10px;cursor:pointer}
.card>.h b{flex:1;text-transform:capitalize}.card>.c{padding:4px 10px 10px;display:none}.card.open>.c{display:block}
label{display:block;font-size:11px;color:var(--m);margin:8px 0 3px;text-transform:uppercase;letter-spacing:.04em}
input[type=text],textarea{width:100%;background:#0e1222;color:var(--t);border:1px solid var(--b);border-radius:7px;padding:7px 9px;font:inherit}textarea{min-height:64px;resize:vertical}
.it{border:1px dashed var(--b);border-radius:8px;padding:6px 8px;margin:6px 0;background:#131a2d}.row{display:flex;gap:6px;align-items:center}.sm{padding:3px 8px;font-size:12px}
.note{color:#ffd37a;font-size:12px;margin:6px 0}.pic{display:flex;gap:8px;align-items:center}.pic img{height:44px;border-radius:6px;border:1px solid var(--b)}
.dev button.on{border-color:var(--a)}.h2{margin:14px 0 6px;color:var(--m);font-size:12px;text-transform:uppercase}
</style></head><body>
<header><h1>Website editor <span id="nm" style="color:var(--m);font-weight:400"></span></h1><span id="st">loading…</span>
<button class="ai" id="fillall">✨ AI: fill whole site</button><button id="snap">Save version</button><button id="zip" class="pri">Make zip</button><button id="fold">Open folder</button></header>
<main><div id="L"><div id="tabs"></div><div id="body"></div></div>
<div id="R"><div id="bar"><select id="pg"></select><span class="dev"><button data-w="100%" class="on">Desktop</button> <button data-w="820px">Tablet</button> <button data-w="390px">Phone</button></span><button id="rl">Reload</button></div>
<div id="fr"><iframe id="pv"></iframe></div></div></main>
<script>
const T="__TOKEN__";let spec={},tpl={},tab="sec",page=0,saveT=null,busy=0,hasAI=false,lastSave="";
const $=s=>document.querySelector(s);
const esc=s=>String(s==null?"":s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
async function api(p,d){const r=await fetch(p,{method:"POST",headers:{"X-T":T,"Content-Type":"application/json"},body:JSON.stringify(d||{})});const j=await r.json();if(j.error)throw new Error(j.error);return j}
function status(t,bad){const e=$("#st");e.textContent=t;e.style.color=bad?"var(--bad)":"var(--m)"}
function dirty(){status("saving…");clearTimeout(saveT);saveT=setTimeout(save,800)}
async function save(snap){try{const j=await api("/api/spec",{spec,snap:!!snap});status(j.problems&&j.problems.length?"saved · check: "+j.problems.slice(0,2).join("; "):"saved ✓",!!(j.problems&&j.problems.length));reload()}catch(e){status("save failed: "+e.message,1)}}
function reload(){const p=spec.pages[page]||spec.pages[0];const f=p===spec.pages[0]?"index.html":p.slug+".html";const fr=$("#pv");const y=(fr.contentWindow&&fr.contentWindow.scrollY)||0;fr.onload=()=>{try{fr.contentWindow.scrollTo(0,y)}catch(e){}};fr.src="/s/"+T+"/"+f+"?"+Date.now()}
function pgSel(){$("#pg").innerHTML=spec.pages.map((p,i)=>`<option value="${i}" ${i==page?"selected":""}>${esc(p.title||p.slug)}</option>`).join("")}
$("#pg").onchange=e=>{page=+e.target.value;render();reload()};
document.querySelectorAll(".dev button").forEach(b=>b.onclick=()=>{document.querySelectorAll(".dev button").forEach(x=>x.classList.remove("on"));b.classList.add("on");$("#pv").style.width=b.dataset.w});
$("#rl").onclick=reload;
function tabs(){$("#tabs").innerHTML=[["sec","Sections"],["set","Site settings"],["pic","Pictures"],["his","History"]].map(([k,v])=>`<button class="${tab==k?"on":""}" onclick="tab='${k}';render()">${v}</button>`).join("")}
function render(){tabs();pgSel();const b=$("#body");if(tab=="sec")secView(b);else if(tab=="set")setView(b);else if(tab=="pic")picView(b);else hisView(b)}
// ---------- generic form
const LONG=/^(text|subtitle|description|a|bio|address|facts|summary)$/;
function fld(o,k,onch){const v=o[k];if(KEEP.has(k))return"";
 if(typeof v==="boolean"){const l=document.createElement("div");l.innerHTML=`<label><input type="checkbox" ${v?"checked":""}> ${esc(nice(k))}</label>`;l.querySelector("input").onchange=e=>{o[k]=e.target.checked;onch()};return l}
 if(typeof v==="string"||typeof v==="number"||v==null){const w=document.createElement("div");
  if(k==="layout"){w.innerHTML=`<label>layout</label><select>${["split","center"].map(x=>`<option ${v==x?"selected":""}>${x}</option>`).join("")}</select>`;w.querySelector("select").onchange=e=>{o[k]=e.target.value;onch()};return w}
  if(/^(image|logo|file)$/.test(k)){w.innerHTML=`<label>${esc(nice(k))}</label><div class="pic">${v?`<img src="/s/${T}/${esc(v)}">`:""}<button class="sm">Upload…</button>${hasAI&&k=="image"?'<button class="sm ai">✨ AI picture</button>':""}${v?'<button class="sm">Remove</button>':""}</div>`;
   const bs=w.querySelectorAll("button");bs[0].onclick=()=>upload("",p=>{o[k]=p;onch(true)});let i=1;if(hasAI&&k=="image"){bs[i++].onclick=()=>aiPic("",p=>{o[k]=p;onch(true)})}if(v)bs[i].onclick=()=>{o[k]="";onch(true)};return w}
  const long=LONG.test(k)||String(v||"").length>70;w.innerHTML=`<label>${esc(nice(k))}</label>`+(long?`<textarea>${esc(v)}</textarea>`:`<input type="text" value="${esc(v)}">`);
  w.querySelector(long?"textarea":"input").oninput=e=>{o[k]=e.target.value;onch()};return w}
 if(Array.isArray(v))return arr(o,k,onch);
 if(typeof v==="object"){const w=document.createElement("div");w.innerHTML=`<label>${esc(nice(k))}</label>`;const box=document.createElement("div");box.className="it";Object.keys(v).forEach(kk=>{const f=fld(v,kk,onch);if(f)box.append(f)});w.append(box);return w}
 return""}
const KEEP=new Set(["id","type","nav","highlight","show_map_x"]);
function nice(k){return k.replace(/_/g," ")}
function arr(o,k,onch){const a=o[k],w=document.createElement("div");w.innerHTML=`<label>${esc(nice(k))} (${a.length})</label>`;
 a.forEach((it,i)=>{const b=document.createElement("div");b.className="it";
  const bar=document.createElement("div");bar.className="row";bar.innerHTML=`<span style="flex:1;color:var(--m)">#${i+1}</span><button class="sm">↑</button><button class="sm">↓</button><button class="sm">✕</button>`;
  const [u,d,x]=bar.querySelectorAll("button");u.onclick=()=>{if(i>0){[a[i-1],a[i]]=[a[i],a[i-1]];onch(true)}};d.onclick=()=>{if(i<a.length-1){[a[i+1],a[i]]=[a[i],a[i+1]];onch(true)}};x.onclick=()=>{a.splice(i,1);onch(true)};b.append(bar);
  if(it&&typeof it==="object")Object.keys(it).forEach(kk=>{const f=fld(it,kk,onch);if(f)b.append(f)});
  else{const t=document.createElement("input");t.type="text";t.value=it;t.oninput=e=>{a[i]=e.target.value;onch()};b.append(t)}
  w.append(b)});
 const add=document.createElement("button");add.className="sm";add.textContent="+ add";add.onclick=()=>{const last=a[a.length-1];if(last&&typeof last==="object"){const n={};Object.keys(last).forEach(kk=>n[kk]=Array.isArray(last[kk])?[]:(typeof last[kk]==="boolean"?last[kk]:""));a.push(n)}else a.push("");onch(true)};w.append(add);return w}
function after(struct){if(struct)render();dirty()}
// ---------- sections
function secView(b){b.innerHTML="";const p=spec.pages[page];
 const top=document.createElement("div");top.className="row";top.style.marginBottom="10px";top.innerHTML=`<input type="text" id="ptitle" value="${esc(p.title||"")}" style="flex:1" placeholder="page title"><button class="sm" id="addpg">+ page</button>${page>0?'<button class="sm" id="delpg">delete page</button>':""}`;b.append(top);
 $("#ptitle").oninput=e=>{p.title=e.target.value;const m=spec.menu&&spec.menu.find(x=>x.slug===p.slug);if(m)m.title=p.title;dirty();pgSel()};
 $("#addpg").onclick=()=>{const t=prompt("Name of the new page (e.g. Services)");if(!t)return;const slug=t.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"")||"page"+spec.pages.length;spec.pages.push({slug,title:t,sections:[{type:"pagehead",crumb:"",title:t,subtitle:""},{type:"text",title:t,text:"Write here."}]});if(spec.menu)spec.menu.push({title:t,slug});page=spec.pages.length-1;render();dirty()};
 if(page>0)$("#delpg").onclick=()=>{if(!confirm("Delete this page?"))return;const s=p.slug;spec.pages.splice(page,1);if(spec.menu)spec.menu=spec.menu.filter(x=>x.slug!==s);page=0;render();dirty()};
 p.sections.forEach((s,i)=>{const c=document.createElement("div");c.className="card"+(open[page+"_"+i]?" open":"");
  const lbl=s.title||(s.slides&&s.slides[0]&&s.slides[0].title)||"";
  c.innerHTML=`<div class="h"><b>${esc(s.type.replace("_"," "))}</b><span style="color:var(--m);font-size:12px;max-width:150px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis">${esc(lbl)}</span><button class="sm ai" title="AI write from facts">✨ AI</button><button class="sm">↑</button><button class="sm">↓</button><button class="sm">✕</button></div><div class="c"></div>`;
  const bs=c.querySelectorAll(".h button");c.querySelector(".h").onclick=e=>{if(e.target.tagName!=="BUTTON"){c.classList.toggle("open");open[page+"_"+i]=c.classList.contains("open")}};
  bs[0].onclick=e=>{e.stopPropagation();aiMenu(s,i,bs[0])};bs[1].onclick=()=>{if(i>0){[p.sections[i-1],p.sections[i]]=[p.sections[i],p.sections[i-1]];render();dirty()}};bs[2].onclick=()=>{if(i<p.sections.length-1){[p.sections[i+1],p.sections[i]]=[p.sections[i],p.sections[i+1]];render();dirty()}};bs[3].onclick=()=>{if(confirm("Remove this section?")){p.sections.splice(i,1);render();dirty()}};
  const body=c.querySelector(".c");Object.keys(s).forEach(k=>{if(k==="type")return;const f=fld(s,k,after);if(f)body.append(f)});b.append(c)});
 const add=document.createElement("div");add.className="row";add.innerHTML=`<select id="nt">${Object.keys(tpl).map(t=>`<option>${t}</option>`).join("")}</select><button class="sm" id="addsec">+ add section</button>`;b.append(add);
 $("#addsec").onclick=()=>{const t=$("#nt").value;p.sections.push(JSON.parse(JSON.stringify(tpl[t])));open[page+"_"+(p.sections.length-1)]=1;render();dirty()}}
const open={};
function aiMenu(s,i,btn){const m=prompt("AI action:\n1 = write / fill from my facts\n2 = improve wording\n3 = translate (you will be asked the language)\n(type 1, 2 or 3)","1");if(!m)return;let mode=m=="2"?"improve":m=="3"?"translate":"fill",lang="";if(mode=="translate"){lang=prompt("Translate into which language? (e.g. Arabic, Urdu, French)","Arabic");if(!lang)return}aiSec(page,i,mode,lang,btn)}
async function aiSec(pg,i,mode,lang,btn){if(btn)btn.disabled=true;status("AI is writing… (local model, can take a minute)");try{await flush();const j=await api("/api/ai",{spec,page:pg,index:i,mode,lang});spec.pages[pg].sections[i]=j.section;open[pg+"_"+i]=1;render();await save(true);if(j.note)status(j.note,1);return j}catch(e){status("AI failed: "+e.message,1);throw e}finally{if(btn)btn.disabled=false}}
async function flush(){clearTimeout(saveT);await api("/api/spec",{spec,snap:false})}
$("#fillall").onclick=async()=>{if(!(spec.facts||"").trim()){tab="set";render();alert("First type the business facts (Site settings tab). The AI writes ONLY from them.");return}
 if(!confirm("AI will rewrite every section of every page from your facts (old version is saved in History). Continue?"))return;const bt=$("#fillall");bt.disabled=true;
 try{await api("/api/snapshot",{note:"before AI fill-all"});let n=0,tot=spec.pages.reduce((a,p)=>a+p.sections.filter(s=>!["pagehead"].includes(s.type)).length,0);
  try{const j=await api("/api/ai",{spec,mode:"site"});spec.tagline=j.site.tagline;spec.description=j.site.description}catch(e){}
  for(let pg=0;pg<spec.pages.length;pg++)for(let i=0;i<spec.pages[pg].sections.length;i++){const s=spec.pages[pg].sections[i];if(s.type==="pagehead")continue;n++;status(`AI fill ${n}/${tot}…`);
   try{const j=await api("/api/ai",{spec,page:pg,index:i,mode:"fill"});spec.pages[pg].sections[i]=j.section}catch(e){status("skipped one: "+e.message,1)}
   await api("/api/spec",{spec})}
  render();await save(true);status("AI fill finished ✓ — read every text before publishing")}catch(e){status("AI failed: "+e.message,1)}finally{bt.disabled=false}};
// ---------- settings
function setView(b){b.innerHTML=`<label>Business facts (AI writes ONLY from this - names, services, numbers, phone, email, projects...)</label><textarea id="facts" style="min-height:170px"></textarea>
<div class="row" style="margin-top:6px"><button class="ai sm" id="aisite">✨ AI: tagline + description</button></div>
<div class="h2">Basics</div><div id="basic"></div>
<div class="h2">Colours</div><div class="row"><label style="margin:0">Main</label><input type="color" id="c1"><label style="margin:0">Second</label><input type="color" id="c2"><button class="sm" id="cr">reset</button></div>
<div class="h2">Style</div><select id="style">${["modern-dark","clean-light","luxury","corporate","nature","construction","playful"].map(s=>`<option ${spec.style==s?"selected":""}>${s}</option>`).join("")}</select>
<div class="h2">Contact tools</div><div id="ct"></div><p class="note">Contact form: paste a Formspree / Getform address to receive messages straight to email; empty = opens the visitor's mail program.</p>`;
 $("#facts").value=spec.facts||"";$("#facts").oninput=e=>{spec.facts=e.target.value;dirty()};
 const bas=$("#basic");["brand","tagline","description","footer","lang"].forEach(k=>{if(spec[k]==null)spec[k]="";const f=fld(spec,k,dirty);if(f)bas.append(f)});
 const ct=$("#ct");[["whatsapp","WhatsApp number with country code (e.g. 971501234567)"],["form_endpoint","Contact form address (https://formspree.io/f/...)"]].forEach(([k,l])=>{const w=document.createElement("div");w.innerHTML=`<label>${l}</label><input type="text" value="${esc(spec[k]||"")}">`;w.querySelector("input").oninput=e=>{spec[k]=e.target.value;dirty()};ct.append(w)});
 const col=spec.colors||{};$("#c1").value=col.accent||"#3b82f6";$("#c2").value=col.accent2||"#22d3ee";
 const setc=()=>{spec.colors={accent:$("#c1").value,accent2:$("#c2").value};dirty()};$("#c1").oninput=setc;$("#c2").oninput=setc;$("#cr").onclick=()=>{delete spec.colors;dirty();render()};
 $("#style").onchange=e=>{spec.style=e.target.value;dirty()};
 $("#aisite").onclick=async e=>{e.target.disabled=true;status("AI is writing…");try{await flush();const j=await api("/api/ai",{spec,mode:"site"});spec.tagline=j.site.tagline;spec.description=j.site.description;render();await save(true)}catch(x){status("AI failed: "+x.message,1)}e.target.disabled=false}}
// ---------- pictures
function picView(b){b.innerHTML=`<div class="h2">Logo</div><div id="lg"></div><div class="h2">Hero picture (top of home page)</div><div id="hr"></div><div class="h2">About picture</div><div id="ab"></div>
<p class="note">Pictures made by AI are marked as AI-generated in your own publishing notes: say so if you publish them. Uploaded pictures are resized to max 1600 px.</p>`;
 const mk=(id,key,target,url,prompt)=>{const w=$(id);w.innerHTML=`<div class="pic">${url?`<img src="/s/${T}/${url}?${Date.now()}">`:"<span style='color:var(--m)'>none</span>"}<button class="sm">Upload…</button>${hasAI&&target!="logo"?'<button class="sm ai">✨ AI picture</button>':""}</div>`;
  const bs=w.querySelectorAll("button");bs[0].onclick=()=>upload(target,p=>{if(key)spec[key]=p;dirty();setTimeout(render,300)});if(bs[1])bs[1].onclick=()=>aiPic(target,p=>{dirty();setTimeout(render,300)},prompt)};
 mk("#lg","logo","logo",spec.logo||"");mk("#hr","","hero","assets/hero.jpg",spec.brand+" "+(spec.description||""));mk("#ab","","about","assets/about.jpg",spec.brand+" team at work "+(spec.description||""))}
function upload(target,cb){const i=document.createElement("input");i.type="file";i.accept="image/*";i.onchange=()=>{const f=i.files[0];if(!f)return;const r=new FileReader();r.onload=async()=>{status("uploading…");try{const j=await api("/api/upload",{data:r.result,target,name:f.name});cb(j.path);status("picture added ✓")}catch(e){status("upload failed: "+e.message,1)}};r.readAsDataURL(f)};i.click()}
async function aiPic(target,cb,def){const p=prompt("Describe the picture (English works best):",def||"");if(!p)return;status("AI is painting… (1-3 minutes, the GPU is busy)");try{const j=await api("/api/aiimage",{prompt:p,target});cb(j.path);status("AI picture ready ✓")}catch(e){status("AI picture failed: "+e.message,1)}}
// ---------- history
async function hisView(b){b.innerHTML="loading…";const j=await api("/api/history");b.innerHTML=(j.items.length?"":"<p class='note'>No saved versions yet. A version is saved automatically every few minutes and before every AI action.</p>")+j.items.map(x=>`<div class="card"><div class="h"><b style="text-transform:none">${esc(x.id.replace(".json","").replace(/(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)/,"$1-$2-$3 $4:$5:$6"))}</b><span style="color:var(--m)">${esc(x.note)}</span><button class="sm">Restore</button></div></div>`).join("");
 b.querySelectorAll(".card button").forEach((bt,i)=>bt.onclick=async()=>{if(!confirm("Go back to this version? (current one is kept in History)"))return;const r=await api("/api/restore",{id:j.items[i].id});spec=r.spec;page=0;tab="sec";render();reload();status("restored ✓")})}
$("#snap").onclick=async()=>{await flush();await api("/api/snapshot",{note:"manual"});status("version saved ✓")};
$("#zip").onclick=async()=>{await flush();const j=await api("/api/zip");status("zip ready: "+j.zip);alert("Zip for hosting / sending:\n"+j.zip)};
$("#fold").onclick=()=>api("/api/openfolder");
(async()=>{try{const j=await api("/api/spec");spec=j.spec;tpl=j.templates;hasAI=j.ai_image;$("#nm").textContent="· "+(spec.brand||"");render();reload();status("ready")}catch(e){status("cannot load: "+e.message,1)}})();
addEventListener("beforeunload",()=>{});
</script></body></html>"""
