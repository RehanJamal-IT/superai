"""
WEBSITE STUDIO - SuperAI builds a complete, modern, responsive STATIC website (HTML + CSS + JS) from your idea.

How it works (this is why the result looks professional instead of random):
  1. The AI brain writes the CONTENT as structured data (headline, sections, texts) - it does not hand-write CSS.
  2. A hand-made design system (6 styles, responsive, dark/light, animations, accessibility, SEO) turns that data into pages.
  3. Files are saved in  D:\\SuperAI\\data\\websites\\<name>\\  (index.html, assets, sitemap, robots, README, zip) and opened.
  4. edit_website changes the saved content ("make the hero shorter", "add a FAQ") and rebuilds in seconds.

Honest limits: it is a static site (no login, no database, no payments). The AI writes the words, check facts, prices, phone numbers
and legal text yourself. It never invents customer reviews or statistics: those sections appear only if you supply the real data.
"Best website in the world" is not something a program can promise; this gives a clean, fast, professional base you then refine.
"""
import html as _h
import json
import os
import re
import shutil
import time
import zipfile
from html.parser import HTMLParser

try:
    from tools.registry import tool
except Exception:
    def tool(*a, **k):
        return lambda f: f

try:
    from core.config import DATA_DIR
except Exception:
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

OUT = os.path.join(DATA_DIR, "websites")

# ------------------------------------------------------------------ design system
THEMES = {
    "modern-dark": dict(bg="#0b0f1a", bg2="#111827", fg="#e8ecf5", muted="#9aa6bd", card="#141b2d", border="#243049", accent="#6366f1",
                        accent2="#22d3ee", onacc="#ffffff", head="'Inter',system-ui,'Segoe UI',Roboto,sans-serif", radius="16px",
                        font="Inter:wght@400;500;600;700;800", dark=True),
    "clean-light": dict(bg="#ffffff", bg2="#f4f6fb", fg="#0f172a", muted="#51607a", card="#ffffff", border="#e3e8f2", accent="#2563eb",
                        accent2="#7c3aed", onacc="#ffffff", head="'Inter',system-ui,'Segoe UI',Roboto,sans-serif", radius="14px",
                        font="Inter:wght@400;500;600;700;800", dark=False),
    "luxury": dict(bg="#0c0a09", bg2="#15110e", fg="#f5efe6", muted="#b9ab98", card="#17130f", border="#33291d", accent="#d4af37",
                   accent2="#f0d68a", onacc="#1a1405", head="'Playfair Display',Georgia,'Times New Roman',serif", radius="4px",
                   font="Playfair+Display:wght@500;700|Inter:wght@400;500;600", dark=True),
    "corporate": dict(bg="#f8fafc", bg2="#eef2f7", fg="#0b1f3a", muted="#4a5d78", card="#ffffff", border="#dde5ef", accent="#0b5fff",
                      accent2="#00a3a3", onacc="#ffffff", head="'Poppins','Segoe UI',system-ui,sans-serif", radius="10px",
                      font="Poppins:wght@400;500;600;700", dark=False),
    "nature": dict(bg="#f6f8f3", bg2="#ebf1e5", fg="#14281d", muted="#506557", card="#ffffff", border="#d9e3d0", accent="#2f855a",
                   accent2="#d69e2e", onacc="#ffffff", head="'Poppins','Segoe UI',system-ui,sans-serif", radius="20px",
                   font="Poppins:wght@400;500;600;700", dark=False),
    "construction": dict(bg="#ffffff", bg2="#f2f4f8", fg="#0c1b33", muted="#4b5b73", card="#ffffff", border="#dbe1ec", accent="#f2a900",
                         accent2="#ff7a00", onacc="#111111", head="'Poppins','Segoe UI',system-ui,sans-serif", radius="6px",
                         font="Poppins:wght@400;500;600;700;800", dark=False, navy="#0b2545"),
    "playful": dict(bg="#fffaf0", bg2="#fff1d6", fg="#1f1a3d", muted="#5d5782", card="#ffffff", border="#f2dfb8", accent="#ff5a5f",
                    accent2="#ffb400", onacc="#ffffff", head="'Poppins','Segoe UI',system-ui,sans-serif", radius="26px",
                    font="Poppins:wght@400;500;600;700;800", dark=False),
}
THEME_ALIASES = {"dark": "modern-dark", "modern": "modern-dark", "tech": "modern-dark", "light": "clean-light", "clean": "clean-light",
                 "minimal": "clean-light", "gold": "luxury", "premium": "luxury", "elegant": "luxury", "business": "corporate",
                 "blue": "corporate", "contractor": "construction", "construction": "construction", "industrial": "construction", "engineering": "construction", "realestate": "construction", "green": "nature", "eco": "nature", "fun": "playful", "kids": "playful", "colorful": "playful"}

CSS = """
:root{--bg:%(bg)s;--bg2:%(bg2)s;--fg:%(fg)s;--muted:%(muted)s;--card:%(card)s;--border:%(border)s;--accent:%(accent)s;--accent2:%(accent2)s;--onacc:%(onacc)s;--r:%(radius)s;--head:%(head)s;--body:'Inter',system-ui,'Segoe UI',Roboto,'Noto Naskh Arabic',sans-serif;--max:1160px;--navy:%(navy)s}
*{box-sizing:border-box}html{scroll-behavior:smooth;-webkit-text-size-adjust:100%%}
body{margin:0;background:var(--bg);color:var(--fg);font:400 17px/1.7 var(--body);-webkit-font-smoothing:antialiased;overflow-x:hidden}
img{max-width:100%%;display:block}a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
h1,h2,h3{font-family:var(--head);line-height:1.15;margin:0 0 .5em;letter-spacing:-.02em}
h1{font-size:clamp(2.3rem,6vw,4.4rem);font-weight:800}h2{font-size:clamp(1.8rem,4vw,2.8rem);font-weight:700}h3{font-size:1.25rem;font-weight:600}
p{margin:0 0 1em;color:var(--muted)}.wrap{max-width:var(--max);margin:0 auto;padding:0 24px}
.skip{position:absolute;left:-999px}.skip:focus{left:12px;top:12px;background:var(--accent);color:var(--onacc);padding:8px 14px;border-radius:8px;z-index:99}
header.nav{position:sticky;top:0;z-index:50;backdrop-filter:saturate(1.4) blur(14px);-webkit-backdrop-filter:saturate(1.4) blur(14px);background:color-mix(in srgb,var(--bg) 78%%,transparent);border-bottom:1px solid var(--border)}
.nav .wrap{display:flex;align-items:center;justify-content:space-between;height:68px}.brand{font:800 1.3rem var(--head);color:var(--fg);letter-spacing:-.02em;display:flex;gap:10px;align-items:center}
.brand i{width:30px;height:30px;border-radius:9px;background:linear-gradient(135deg,var(--accent),var(--accent2));display:inline-block}
.menu{display:flex;gap:26px;align-items:center}.menu a{color:var(--muted);font-weight:500;font-size:.95rem}.menu a:hover,.menu a.on{color:var(--fg);text-decoration:none}
.burger{display:none;background:none;border:1px solid var(--border);color:var(--fg);border-radius:10px;padding:8px 12px;font-size:1.1rem;cursor:pointer}
.btn{display:inline-block;padding:14px 26px;border-radius:calc(var(--r) - 2px);font-weight:600;border:1px solid transparent;transition:transform .2s,box-shadow .2s,background .2s;cursor:pointer;font-size:1rem}
.btn:hover{transform:translateY(-2px);text-decoration:none}.btn.p{background:linear-gradient(135deg,var(--accent),var(--accent2));color:var(--onacc);box-shadow:0 10px 30px -10px var(--accent)}
.btn.s{background:transparent;border-color:var(--border);color:var(--fg)}.btn.s:hover{border-color:var(--accent)}
section{padding:96px 0;position:relative}section.alt{background:var(--bg2)}.eyebrow{display:inline-block;font-weight:600;font-size:.8rem;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);margin-bottom:14px}
.head{max-width:720px;margin:0 auto 56px;text-align:center}.head p{font-size:1.1rem}
.hero{padding:110px 0 90px;overflow:hidden}.hero .wrap{display:grid;grid-template-columns:1.1fr .9fr;gap:56px;align-items:center}.hero.center .wrap{grid-template-columns:1fr;text-align:center}
.hero.center p{margin-inline:auto}.hero p.lead{font-size:1.2rem;max-width:560px}.cta-row{display:flex;gap:14px;flex-wrap:wrap;margin-top:30px}.hero.center .cta-row{justify-content:center}
.blob{position:absolute;filter:blur(90px);opacity:.35;border-radius:50%%;z-index:0;animation:float 14s ease-in-out infinite}.b1{width:420px;height:420px;background:var(--accent);top:-120px;inset-inline-end:-80px}
.b2{width:360px;height:360px;background:var(--accent2);bottom:-140px;inset-inline-start:-100px;animation-delay:-6s}.hero .wrap{position:relative;z-index:1}
@keyframes float{50%%{transform:translate(30px,-30px) scale(1.08)}}
.hero-img{border-radius:calc(var(--r) + 8px);border:1px solid var(--border);box-shadow:0 30px 80px -30px rgba(0,0,0,.45);aspect-ratio:4/3;object-fit:cover;width:100%%}
.art{border-radius:calc(var(--r) + 8px);aspect-ratio:4/3;background:linear-gradient(135deg,var(--accent),var(--accent2));position:relative;overflow:hidden;box-shadow:0 30px 80px -30px var(--accent)}
.art:before,.art:after{content:"";position:absolute;border-radius:50%%;background:rgba(255,255,255,.18)}.art:before{width:60%%;height:60%%;top:-15%%;inset-inline-end:-10%%}.art:after{width:45%%;height:45%%;bottom:-12%%;inset-inline-start:-8%%}
.grid{display:grid;gap:24px}.g3{grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}.g2{grid-template-columns:repeat(auto-fit,minmax(340px,1fr))}
.card{background:var(--card);border:1px solid var(--border);border-radius:var(--r);padding:30px;transition:transform .25s,border-color .25s,box-shadow .25s}
.card:hover{transform:translateY(-6px);border-color:var(--accent);box-shadow:0 20px 50px -25px var(--accent)}.ico{width:52px;height:52px;border-radius:14px;display:grid;place-items:center;font-size:1.5rem;background:color-mix(in srgb,var(--accent) 14%%,transparent);margin-bottom:18px}
.split{display:grid;grid-template-columns:1fr 1fr;gap:56px;align-items:center}ul.tick{list-style:none;padding:0;margin:18px 0 0}ul.tick li{padding-inline-start:30px;position:relative;margin-bottom:10px;color:var(--fg)}
ul.tick li:before{content:"\\2713";position:absolute;inset-inline-start:0;color:var(--accent);font-weight:800}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:24px;text-align:center}.stat b{display:block;font:800 clamp(2.2rem,5vw,3.4rem) var(--head);background:linear-gradient(135deg,var(--accent),var(--accent2));-webkit-background-clip:text;background-clip:text;color:transparent}
.steps{counter-reset:s}.step{position:relative;padding-top:6px}.step:before{counter-increment:s;content:counter(s);display:grid;place-items:center;width:44px;height:44px;border-radius:50%%;background:linear-gradient(135deg,var(--accent),var(--accent2));color:var(--onacc);font-weight:800;margin-bottom:16px}
details{background:var(--card);border:1px solid var(--border);border-radius:var(--r);padding:20px 24px;margin-bottom:14px}summary{cursor:pointer;font-weight:600;color:var(--fg);list-style:none;display:flex;justify-content:space-between;gap:16px}
summary::after{content:"+";color:var(--accent);font-size:1.4rem;line-height:1}details[open] summary::after{content:"\\2212"}details p{margin:14px 0 0}
.price{text-align:center}.price .amt{font:800 2.6rem var(--head);color:var(--fg)}.price.hot{border-color:var(--accent);box-shadow:0 20px 60px -30px var(--accent)}
.cta{text-align:center;background:linear-gradient(135deg,var(--accent),var(--accent2));color:var(--onacc);border-radius:calc(var(--r) + 10px);padding:64px 28px}.cta h2,.cta p{color:var(--onacc)}.cta .btn.p{background:var(--onacc);color:var(--accent);box-shadow:none}
form.contact{display:grid;gap:14px}input,textarea{width:100%%;background:var(--card);border:1px solid var(--border);color:var(--fg);padding:14px 16px;border-radius:calc(var(--r) - 4px);font:inherit}
input:focus,textarea:focus{outline:2px solid var(--accent);border-color:transparent}.info p{color:var(--fg);margin-bottom:.4em}.gal{aspect-ratio:1;border-radius:var(--r);display:flex;align-items:flex-end;padding:18px;color:#fff;font-weight:600;background:linear-gradient(135deg,var(--accent),var(--accent2))}
.gal:nth-child(2n){background:linear-gradient(135deg,var(--accent2),var(--accent))}.gal img{width:100%%;height:100%%;object-fit:cover;border-radius:var(--r)}
footer{border-top:1px solid var(--border);padding:44px 0;color:var(--muted);font-size:.92rem}footer .wrap{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap}footer a{color:var(--muted)}
.rv{opacity:0;transform:translateY(26px);transition:opacity .8s ease,transform .8s ease}.rv.in{opacity:1;transform:none}
.tg{background:none;border:1px solid var(--border);color:var(--fg);width:40px;height:40px;border-radius:50%%;cursor:pointer;font-size:1rem}

.slider{position:relative;min-height:min(78vh,680px);display:flex;align-items:center;color:#fff;overflow:hidden;background:#0b2545}
.slide{position:absolute;inset:0;display:flex;align-items:center;opacity:0;transition:opacity 1s ease;background-size:cover;background-position:center}
.slide.active{opacity:1;z-index:1}.slide:before{content:"";position:absolute;inset:0;background:linear-gradient(90deg,rgba(6,18,38,.88),rgba(6,18,38,.35))}
.slide.g0{background-image:linear-gradient(135deg,#0b2545,#13315c 55%%,#1d4e89)}.slide.g1{background-image:linear-gradient(135deg,#10233f,#1b3a63 50%%,#f2a900 160%%)}.slide.g2{background-image:linear-gradient(135deg,#0a1a30,#12365e 60%%,#ff7a00 190%%)}
.slide .wrap{position:relative;z-index:2}.slide h1{color:#fff;max-width:760px}.slide p{color:#e3e9f4;font-size:1.2rem;max-width:620px}
.sl-ctl{position:absolute;z-index:5;inset-inline:0;bottom:26px;display:flex;justify-content:center;gap:10px}.sl-ctl button{width:34px;height:6px;border-radius:4px;border:0;background:rgba(255,255,255,.35);cursor:pointer;padding:0}.sl-ctl button.on{background:var(--accent);width:54px}
.slider .sp{min-height:min(78vh,680px);visibility:hidden}
.pc{padding:0;overflow:hidden;display:flex;flex-direction:column}.pc .pi{aspect-ratio:16/10;background:linear-gradient(135deg,var(--navy,var(--accent)),var(--accent2));position:relative}.pc .pi img{width:100%%;height:100%%;object-fit:cover}
.pc .tag{position:absolute;top:14px;inset-inline-start:14px;background:var(--accent);color:var(--onacc);font-size:.72rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;padding:5px 10px;border-radius:4px}
.pc .pb{padding:24px;flex:1}.pc dl{margin:14px 0 0;display:grid;grid-template-columns:auto 1fr;gap:6px 14px;font-size:.92rem}.pc dt{color:var(--muted)}.pc dd{margin:0;color:var(--fg);font-weight:600}
.badges{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:20px}.badge{display:flex;gap:16px;align-items:flex-start;background:var(--card);border:1px solid var(--border);border-inline-start:5px solid var(--accent);padding:22px;border-radius:var(--r)}
.badge b{display:block;font:700 1.05rem var(--head);color:var(--fg)}.badge span{font-size:1.8rem}.chips{display:flex;flex-wrap:wrap;gap:12px;justify-content:center}.chip{padding:14px 26px;border:1px solid var(--border);border-radius:var(--r);background:var(--card);font:600 1.05rem var(--head);color:var(--fg)}
.pagehead{padding:90px 0 70px;background:linear-gradient(135deg,var(--navy,#0b2545),#13315c);color:#fff}.pagehead h1{color:#fff;font-size:clamp(2rem,5vw,3.2rem);margin:0}.pagehead p{color:#cfd9ea;margin:12px 0 0;max-width:720px}.crumb{font-size:.85rem;color:var(--accent);font-weight:600;letter-spacing:.08em;text-transform:uppercase;margin-bottom:10px}
.oc a{display:inline-block;margin-inline-end:16px;font-weight:600}.oc p{color:var(--fg);margin-bottom:.5em}.dl{display:inline-flex;gap:10px;align-items:center}
.dd{position:relative}.dd>a:after{content:" \\25BE";font-size:.8em}.dd>div{display:none;position:absolute;top:100%%;inset-inline-start:-14px;min-width:230px;background:var(--card);border:1px solid var(--border);border-radius:var(--r);padding:8px;box-shadow:0 20px 50px -20px rgba(0,0,0,.35)}
.dd:hover>div,.dd:focus-within>div{display:block}.dd>div a{display:block;padding:9px 14px;border-radius:6px;white-space:nowrap}.dd>div a:hover{background:var(--bg2);text-decoration:none}
.vid{aspect-ratio:16/9;width:100%%;border:0;border-radius:var(--r)}.job{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;align-items:center}
@media(max-width:860px){.dd>div{position:static;display:block;border:0;box-shadow:none;padding:0 0 0 14px;background:none}.dd>a:after{content:""}.slider{min-height:70vh}}

.draft{position:fixed;bottom:14px;inset-inline-start:14px;z-index:60;background:#111;color:#fff;font:600 12px var(--body);padding:8px 14px;border-radius:999px;opacity:.92;letter-spacing:.03em}
.wa{position:fixed;bottom:18px;inset-inline-end:18px;z-index:60;width:58px;height:58px;border-radius:50%%;background:#25d366;display:grid;place-items:center;box-shadow:0 10px 30px -8px rgba(0,0,0,.5);transition:transform .2s}.wa:hover{transform:scale(1.08);text-decoration:none}
.map{width:100%%;height:200px;border:0;border-radius:calc(var(--r) - 2px);margin-top:14px}.thanks{padding:18px;border-radius:var(--r);background:color-mix(in srgb,var(--accent) 14%%,transparent);color:var(--fg);font-weight:600}
@media(max-width:860px){.hero .wrap,.split{grid-template-columns:1fr}.hero{padding:70px 0 60px}section{padding:68px 0}.burger{display:block}
.menu{position:absolute;top:68px;inset-inline:0;background:var(--bg);flex-direction:column;padding:22px;border-bottom:1px solid var(--border);display:none;gap:18px;align-items:flex-start}.menu.open{display:flex}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.rv{opacity:1;transform:none}}
:root[data-t=dark]{--bg:#0b0f1a;--bg2:#111827;--fg:#e8ecf5;--muted:#9aa6bd;--card:#141b2d;--border:#243049}
:root[data-t=light]{--bg:#ffffff;--bg2:#f4f6fb;--fg:#0f172a;--muted:#51607a;--card:#ffffff;--border:#e3e8f2}
"""

JS = """
(function(){var d=document;
var b=d.querySelector('.burger'),m=d.querySelector('.menu');if(b&&m){b.addEventListener('click',function(){var o=m.classList.toggle('open');b.setAttribute('aria-expanded',o)})}
var io=('IntersectionObserver' in window)?new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}})},{threshold:.12}):null;
d.querySelectorAll('.rv').forEach(function(el){io?io.observe(el):el.classList.add('in')});
function count(el){var t=parseFloat(el.dataset.n),s=el.dataset.s||'',p=el.dataset.p||'',st=null;if(isNaN(t)){return}
(function f(ts){st=st||ts;var k=Math.min(1,(ts-st)/1400);el.textContent=p+Math.round(t*k).toLocaleString()+s;if(k<1)requestAnimationFrame(f)})(performance.now())}
var so=('IntersectionObserver' in window)?new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){count(e.target);so.unobserve(e.target)}})}):null;
d.querySelectorAll('[data-n]').forEach(function(el){so&&so.observe(el)});
var t=d.querySelector('.tg');try{var sv=localStorage.getItem('t');if(sv)d.documentElement.dataset.t=sv}catch(e){}
if(t){t.addEventListener('click',function(){var cur=d.documentElement.dataset.t||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');var n=cur==='dark'?'light':'dark';d.documentElement.dataset.t=n;try{localStorage.setItem('t',n)}catch(e){}})}
d.querySelectorAll('form.contact').forEach(function(f){f.addEventListener('submit',function(e){e.preventDefault();var ep=f.dataset.endpoint;if(ep){var fd=new FormData(f);fetch(ep,{method:'POST',body:fd,headers:{'Accept':'application/json'}}).then(function(r){var m=d.createElement('div');m.className='thanks';m.textContent=r.ok?(f.dataset.thanks||'Thank you - we received your message.'):'Sorry, sending failed. Please email us directly.';f.replaceWith(m)}).catch(function(){location.href='mailto:'+(f.dataset.mail||'')});return}var a=f.dataset.mail;if(!a)return;var n=f.elements.name.value,msg=f.elements.message.value,em=f.elements.email.value;location.href='mailto:'+a+'?subject='+encodeURIComponent('Message from '+n)+'&body='+encodeURIComponent(msg+'\\n\\n'+n+' ('+em+')')})});

d.querySelectorAll('.slider').forEach(function(sl){var s=sl.querySelectorAll('.slide'),dots=sl.querySelectorAll('.sl-ctl button'),i=0,tm;
function go(n){s[i].classList.remove('active');dots[i]&&dots[i].classList.remove('on');i=(n+s.length)%s.length;s[i].classList.add('active');dots[i]&&dots[i].classList.add('on')}
dots.forEach(function(b,k){b.addEventListener('click',function(){go(k);rs()})});function rs(){clearInterval(tm);if(!matchMedia('(prefers-reduced-motion: reduce)').matches&&s.length>1)tm=setInterval(function(){go(i+1)},6500)}
sl.addEventListener('mouseenter',function(){clearInterval(tm)});sl.addEventListener('mouseleave',rs);rs()});
d.querySelectorAll('.dd>a').forEach(function(a){a.addEventListener('click',function(e){if(innerWidth>860&&a.getAttribute('href')==='#'){e.preventDefault()}})});
var y=d.getElementById('yr');if(y)y.textContent=new Date().getFullYear()})();
"""

E = lambda s: _h.escape(str(s if s is not None else ""), quote=True)


def _rv(i):
    return ' class="rv"' if i is not None else ""


def _icon(x):
    x = str(x or "").strip()
    return E(x[:4]) if x else "\u2728"


def sec_hero(s, ctx):
    title, sub = E(s.get("title", ctx["brand"])), E(s.get("subtitle", ""))
    cta, link = E(s.get("cta", "Get started")), E(s.get("cta_link", "#contact"))
    cta2, link2 = s.get("cta2", ""), E(s.get("cta2_link", "#features"))
    img = ctx.get("hero_img")
    center = "" if img or s.get("layout") != "center" else " center"
    if not img and s.get("layout") != "split":
        center = " center"
    side = (f'<img class="hero-img" src="{E(img)}" alt="{title}" width="1200" height="900" fetchpriority="high">' if img
            else '<div class="art" role="img" aria-label="decorative"></div>') if not center else ""
    eyebrow = f'<span class="eyebrow">{E(s.get("eyebrow"))}</span><br>' if s.get("eyebrow") else ""
    second = f'<a class="btn s" href="{link2}">{E(cta2)}</a>' if cta2 else ""
    return (f'<section class="hero{center}" id="top"><div class="blob b1"></div><div class="blob b2"></div><div class="wrap"><div>'
            f'{eyebrow}<h1>{title}</h1><p class="lead">{sub}</p><div class="cta-row"><a class="btn p" href="{link}">{cta}</a>{second}</div></div>{side}</div></section>')


def _head(s):
    eb = f'<span class="eyebrow">{E(s.get("eyebrow"))}</span>' if s.get("eyebrow") else ""
    t = f'<h2>{E(s.get("title"))}</h2>' if s.get("title") else ""
    p = f'<p>{E(s.get("subtitle"))}</p>' if s.get("subtitle") else ""
    return f'<div class="head rv">{eb}{t}{p}</div>' if (t or p) else ""


def sec_features(s, ctx):
    items = "".join(f'<div class="card rv"><div class="ico">{_icon(i.get("icon"))}</div><h3>{E(i.get("title"))}</h3><p>{E(i.get("text"))}</p></div>'
                    for i in (s.get("items") or [])[:9])
    return f'<section class="alt" id="{E(s.get("id", "features"))}"><div class="wrap">{_head(s)}<div class="grid g3">{items}</div></div></section>'


def sec_about(s, ctx):
    bul = "".join(f"<li>{E(b)}</li>" for b in (s.get("bullets") or [])[:8])
    ul = f'<ul class="tick">{bul}</ul>' if bul else ""
    paras = "".join(f"<p>{E(p)}</p>" for p in ([s.get("text")] if isinstance(s.get("text"), str) else (s.get("text") or [])) if p)
    img = ctx.get("about_img")
    art = (f'<img class="hero-img" src="{E(img)}" alt="{E(s.get("title"))}" loading="lazy" width="1200" height="900">' if img
           else '<div class="art" role="img" aria-label="decorative"></div>')
    return (f'<section id="{E(s.get("id", "about"))}"><div class="wrap split"><div class="rv">{_head({"eyebrow": s.get("eyebrow")}).replace("head rv", "")}'
            f'<h2>{E(s.get("title"))}</h2>{paras}{ul}</div><div class="rv">{art}</div></div></section>')


def sec_stats(s, ctx):
    out = ""
    for i in (s.get("items") or [])[:4]:
        v = str(i.get("value", ""))
        m = re.match(r"^(\D*)([\d,\.]+)(\D*)$", v)
        if m and m.group(2).replace(",", "").replace(".", "").isdigit():
            n = m.group(2).replace(",", "")
            out += f'<div class="stat rv"><b data-n="{E(n)}" data-p="{E(m.group(1))}" data-s="{E(m.group(3))}">{E(v)}</b><p>{E(i.get("label"))}</p></div>'
        else:
            out += f'<div class="stat rv"><b>{E(v)}</b><p>{E(i.get("label"))}</p></div>'
    return f'<section class="alt"><div class="wrap">{_head(s)}<div class="stats">{out}</div></div></section>'


def sec_steps(s, ctx):
    items = "".join(f'<div class="step rv"><h3>{E(i.get("title"))}</h3><p>{E(i.get("text"))}</p></div>' for i in (s.get("items") or [])[:6])
    return f'<section id="{E(s.get("id", "how"))}"><div class="wrap">{_head(s)}<div class="grid g3 steps">{items}</div></div></section>'


def sec_faq(s, ctx):
    items = "".join(f'<details class="rv"><summary>{E(i.get("q"))}</summary><p>{E(i.get("a"))}</p></details>' for i in (s.get("items") or [])[:10])
    return f'<section class="alt" id="{E(s.get("id", "faq"))}"><div class="wrap" style="max-width:820px">{_head(s)}{items}</div></section>'


def sec_pricing(s, ctx):
    cards = ""
    for i, p in enumerate((s.get("plans") or [])[:4]):
        feats = "".join(f"<li>{E(f)}</li>" for f in (p.get("features") or [])[:8])
        hot = " hot" if p.get("highlight") else ""
        cards += (f'<div class="card price rv{hot}"><h3>{E(p.get("name"))}</h3><div class="amt">{E(p.get("price"))}</div><p>{E(p.get("period", ""))}</p>'
                  f'<ul class="tick" style="text-align:start">{feats}</ul><p style="margin-top:22px"><a class="btn {"p" if hot else "s"}" href="#contact">{E(p.get("cta", "Choose"))}</a></p></div>')
    return f'<section id="{E(s.get("id", "pricing"))}"><div class="wrap">{_head(s)}<div class="grid g3">{cards}</div></div></section>'


def sec_gallery(s, ctx):
    tiles = ""
    imgs = ctx.get("gallery_imgs") or []
    for k, i in enumerate((s.get("items") or [])[:8]):
        cap = E(i.get("title") if isinstance(i, dict) else i)
        inner = f'<img src="{E(imgs[k])}" alt="{cap}" loading="lazy">' if k < len(imgs) else cap
        tiles += f'<div class="gal rv" role="img" aria-label="{cap}">{inner}</div>'
    return f'<section id="{E(s.get("id", "gallery"))}"><div class="wrap">{_head(s)}<div class="grid g3">{tiles}</div></div></section>'


def sec_cta(s, ctx):
    return (f'<section><div class="wrap"><div class="cta rv"><h2>{E(s.get("title"))}</h2><p>{E(s.get("subtitle"))}</p>'
            f'<a class="btn p" href="{E(s.get("cta_link", "#contact"))}">{E(s.get("cta", "Contact us"))}</a></div></div></section>')


def sec_contact(s, ctx):
    lines = ""
    for k, lab in (("email", "Email"), ("phone", "Phone"), ("address", "Address"), ("hours", "Hours")):
        if s.get(k):
            v = E(s[k])
            if k == "email":
                v = f'<a href="mailto:{v}">{v}</a>'
            elif k == "phone":
                v = f'<a href="tel:{re.sub(r"[^+0-9]", "", s[k])}">{v}</a>'
            lines += f"<p><b>{lab}:</b> {v}</p>"
    mail = E(s.get("email", ""))
    ep = E(ctx.get("form_endpoint", ""))
    form = (f'<form class="contact rv" data-mail="{mail}" data-endpoint="{ep}"><input name="name" placeholder="Your name" required aria-label="Your name">'
            f'<input name="email" type="email" placeholder="Your email" required aria-label="Your email">'
            f'<textarea name="message" rows="5" placeholder="How can we help?" required aria-label="Message"></textarea>'
            f'<button class="btn p" type="submit">Send message</button></form>') if (mail or ep) else ""
    return (f'<section class="alt" id="contact"><div class="wrap split"><div class="rv info">{_head({"eyebrow": s.get("eyebrow")}).replace("head rv", "")}<h2>{E(s.get("title", "Contact"))}</h2>'
            f'<p>{E(s.get("subtitle", ""))}</p>{lines}</div>{form}</div></section>')


def sec_text(s, ctx):
    paras = "".join(f"<p>{E(p)}</p>" for p in ([s.get("text")] if isinstance(s.get("text"), str) else (s.get("text") or [])) if p)
    return f'<section id="{E(s.get("id", ""))}"><div class="wrap" style="max-width:820px"><div class="rv"><h2>{E(s.get("title"))}</h2>{paras}</div></div></section>'

def _map(addr):
    import urllib.parse
    return "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(str(addr))


def sec_hero_slider(s, ctx):
    slides = (s.get("slides") or [])[:5] or [{"title": ctx["brand"], "subtitle": ""}]
    out, dots = "", ""
    for k, sl in enumerate(slides):
        img = sl.get("image") if str(sl.get("image", "")).startswith("assets/") else ""
        bg = f' style="background-image:url({E(img)})"' if img else ""
        cta = f'<div class="cta-row"><a class="btn p" href="{E(sl.get("cta_link", "#contact"))}">{E(sl.get("cta", "Let us talk"))}</a></div>' if (sl.get("cta") or k == 0) else ""
        out += (f'<div class="slide g{k % 3}{" active" if k == 0 else ""}"{bg}><div class="wrap"><span class="eyebrow">{E(sl.get("eyebrow", ""))}</span>'
                f'<h1>{E(sl.get("title"))}</h1><p>{E(sl.get("subtitle", ""))}</p>{cta}</div></div>')
        dots += f'<button aria-label="Slide {k + 1}"{" class=on" if k == 0 else ""}></button>'
    return f'<section class="slider" id="top" style="padding:0"><div class="sp"></div>{out}<div class="sl-ctl">{dots}</div></section>'


def sec_pagehead(s, ctx):
    crumb = f'<div class="crumb">{E(s.get("crumb", ""))}</div>' if s.get("crumb") else ""
    sub = f'<p>{E(s.get("subtitle"))}</p>' if s.get("subtitle") else ""
    return f'<section class="pagehead" style="padding-bottom:70px"><div class="wrap">{crumb}<h1>{E(s.get("title"))}</h1>{sub}</div></section>'


def sec_projects(s, ctx):
    cards = ""
    for it in (s.get("items") or [])[:12]:
        img = it.get("image") if str(it.get("image", "")).startswith("assets/") else ""
        pic = f'<img src="{E(img)}" alt="{E(it.get("title"))}" loading="lazy">' if img else ""
        tag = f'<span class="tag">{E(it.get("status"))}</span>' if it.get("status") else ""
        meta = "".join(f"<dt>{lab}</dt><dd>{E(it[k])}</dd>" for k, lab in (("client", "Client"), ("value", "Value"), ("location", "Location"), ("year", "Year"), ("scope", "Scope")) if it.get(k))
        cards += f'<article class="card pc rv"><div class="pi">{pic}{tag}</div><div class="pb"><h3>{E(it.get("title"))}</h3><dl>{meta}</dl></div></article>'
    more = f'<p style="text-align:center;margin-top:40px"><a class="btn p" href="{E(s.get("more_link", "projects.html"))}">{E(s.get("more", "View all projects"))}</a></p>' if s.get("more") else ""
    return f'<section id="{E(s.get("id", "projects"))}"><div class="wrap">{_head(s)}<div class="grid g3">{cards}</div>{more}</div></section>'


def sec_certs(s, ctx):
    items = "".join(f'<div class="badge rv"><span>{_icon(i.get("icon") or chr(0x2705))}</span><div><b>{E(i.get("title"))}</b>{E(i.get("text", ""))}</div></div>' for i in (s.get("items") or [])[:8])
    return f'<section class="alt" id="{E(s.get("id", "certifications"))}"><div class="wrap">{_head(s)}<div class="badges">{items}</div></div></section>'


def sec_clients(s, ctx):
    chips = "".join(f'<span class="chip rv">{E(i if isinstance(i, str) else i.get("title"))}</span>' for i in (s.get("items") or [])[:16])
    return f'<section id="{E(s.get("id", "clients"))}"><div class="wrap">{_head(s)}<div class="chips">{chips}</div></div></section>'


def sec_offices(s, ctx):
    cards = ""
    for o in (s.get("items") or [])[:6]:
        lines = ""
        if o.get("address"):
            lines += f'<p>{E(o["address"])}</p>'
        if o.get("phone"):
            lines += f'<p><a href="tel:{re.sub(r"[^+0-9]", "", str(o["phone"]))}">{E(o["phone"])}</a></p>'
        if o.get("email"):
            lines += f'<p><a href="mailto:{E(o["email"])}">{E(o["email"])}</a></p>'
        links = f'<a href="{_map(o["address"])}" target="_blank" rel="noopener">Open in Maps</a>' if o.get("address") else ""
        import urllib.parse as _u
        mp = (f'<iframe class="map" loading="lazy" title="Map" src="https://www.google.com/maps?q={_u.quote(str(o["address"]))}&output=embed"></iframe>'
              if (s.get("show_map") and o.get("address")) else "")
        cards += f'<div class="card oc rv"><h3>{E(o.get("title", "Office"))}</h3>{lines}{links}{mp}</div>'
    return f'<section class="alt" id="{E(s.get("id", "offices"))}"><div class="wrap">{_head(s)}<div class="grid g3">{cards}</div></div></section>'


def sec_careers(s, ctx):
    jobs = ""
    for j in (s.get("items") or [])[:10]:
        mail = E(s.get("email", ""))
        btn = f'<a class="btn s" href="mailto:{mail}?subject={E(j.get("title"))}">Apply</a>' if mail else ""
        jobs += f'<div class="card job rv"><div><h3 style="margin:0">{E(j.get("title"))}</h3><p style="margin:6px 0 0">{E(j.get("text", ""))}</p></div>{btn}</div>'
    return f'<section id="{E(s.get("id", "careers"))}"><div class="wrap" style="max-width:900px">{_head(s)}<div class="grid">{jobs}</div></div></section>'


def sec_download(s, ctx):
    link = s.get("file") if str(s.get("file", "")).startswith("assets/") else ""
    btn = f'<a class="btn p" href="{E(link)}" download>{E(s.get("button", "Download brochure (PDF)"))}</a>' if link else ""
    return f'<section><div class="wrap"><div class="cta rv"><h2>{E(s.get("title"))}</h2><p>{E(s.get("subtitle", ""))}</p>{btn}</div></div></section>'


def sec_video(s, ctx):
    m = re.search(r"(?:v=|youtu\.be/|embed/)([\w-]{11})", str(s.get("url", "")))
    frame = (f'<iframe class="vid" src="https://www.youtube-nocookie.com/embed/{m.group(1)}" title="{E(s.get("title"))}" loading="lazy" allowfullscreen></iframe>'
             if m else '<div class="art" role="img" aria-label="video placeholder"></div>')
    return f'<section class="alt" id="{E(s.get("id", "video"))}"><div class="wrap" style="max-width:960px">{_head(s)}<div class="rv">{frame}</div></div></section>'


RENDER = dict(hero=sec_hero, features=sec_features, about=sec_about, stats=sec_stats, steps=sec_steps, faq=sec_faq, pricing=sec_pricing,
              gallery=sec_gallery, cta=sec_cta, contact=sec_contact, text=sec_text,
              hero_slider=sec_hero_slider, pagehead=sec_pagehead, projects=sec_projects, certs=sec_certs, clients=sec_clients,
              offices=sec_offices, careers=sec_careers, download=sec_download, video=sec_video)


def sec_app(s, ctx):
    """Working software part (booking, shop, quote, jobs, tickets, blog ...) - tools/web_apps.py"""
    from tools import web_apps
    return web_apps.sec_app(s, ctx)


RENDER["app"] = sec_app
from tools import web_pro as PRO          # professional big-company parts (slider, mega menu, catalogue pages ...)
RENDER.update(PRO.RENDER)


def pick_theme(name):
    n = (name or "").lower().strip()
    n = THEME_ALIASES.get(n, n)
    return n if n in THEMES else "modern-dark"



def theme_of(spec):
    """Theme dict with the customer's own colour overrides (spec['colors'] = {accent, accent2, navy})."""
    th = dict(THEMES[pick_theme(spec.get("style"))])
    col = spec.get("colors") if isinstance(spec.get("colors"), dict) else {}
    for k in ("accent", "accent2", "navy"):
        if re.fullmatch(r"#[0-9a-fA-F]{6}", str(col.get(k, ""))):
            th[k] = col[k]
    if "accent" in col or "accent2" in col:
        h = th["accent"]
        r_, g_, b_ = [int(h[i:i + 2], 16) for i in (1, 3, 5)]
        th["onacc"] = "#111111" if (0.299 * r_ + 0.587 * g_ + 0.114 * b_) > 150 else "#ffffff"
    return th


def render_page(spec, page, ctx, nav_pages, multi):
    th = theme_of(spec)
    brand = E(spec.get("brand", "My Website"))
    title = E(page.get("title") or spec.get("brand"))
    if page.get("slug") == "index":
        title = E(spec.get("brand", "")) + (" - " + E(spec.get("tagline", "")) if spec.get("tagline") else "")
    desc = E((page.get("description") or spec.get("description") or spec.get("tagline") or "")[:160])
    lang = E(spec.get("lang", "en"))
    rtl = ' dir="rtl"' if lang[:2] in ("ur", "ar", "fa", "he") else ""
    fonts = f'<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link href="https://fonts.googleapis.com/css2?family={th["font"].replace("|", "&family=")}&display=swap" rel="stylesheet">'
    def _href(slug):
        slug = str(slug or "")
        if slug.startswith(("http", "#", "mailto:", "tel:")):
            return slug
        return "index.html" if slug in ("index", "home", "") else (slug if slug.endswith(".html") else slug + ".html")

    def _item(m):
        if isinstance(m.get("mega_built"), list) or isinstance(m.get("mega"), list):
            return PRO.mega_item({**m, "mega": m.get("mega_built") or m.get("mega")}, _href)
        kids = m.get("children") or []
        if kids:
            return (f'<div class="dd"><a href="#">{E(m.get("title"))}</a><div>' +
                    "".join(f'<a href="{E(_href(k.get("slug") or k.get("link")))}">{E(k.get("title"))}</a>' for k in kids[:10]) + "</div></div>")
        cur = " class=on" if _href(m.get("slug") or m.get("link")) == _href(page.get("slug")) else ""
        return f'<a href="{E(_href(m.get("slug") or m.get("link")))}"{cur}>{E(m.get("title"))}</a>'

    menu = spec.get("menu") if isinstance(spec.get("menu"), list) and spec.get("menu") else [p for p in nav_pages if not p.get("hidden")]
    links = "".join(_item(m) for m in menu[:9])
    if not multi:
        links = "".join(f'<a href="#{E(a)}">{E(t)}</a>' for a, t in ctx["anchors"])
    cta = spec.get("nav_cta")
    ctabtn = f'<a class="btn p" style="padding:10px 18px" href="{E(cta.get("link", "#contact"))}">{E(cta.get("text", "Contact"))}</a>' if cta else ""
    body = "".join(RENDER.get(s.get("type"), sec_text)(s, ctx) for s in page.get("sections", []) if s.get("type") in RENDER)
    if multi and page.get("slug") != "index" and 'id="contact"' not in body:        # CTA links on pages without a contact form -> go to the home page
        body = body.replace('href="#contact"', 'href="index.html#contact"')
        ctabtn = ctabtn.replace('href="#contact"', 'href="index.html#contact"')
    foot = E(spec.get("footer", "")) or brand
    flinks = "".join(f'<a href="{E(p["slug"] + ".html" if multi else "#" + p["slug"])}">{E(p["title"])}</a> &nbsp; ' for p in nav_pages if not p.get("hidden")) if multi else ""
    jsonld = json.dumps({"@context": "https://schema.org", "@type": "Organization", "name": spec.get("brand", ""), "description": spec.get("description", spec.get("tagline", ""))}, ensure_ascii=False)
    fav = "data:image/svg+xml," + "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='9' fill='" + th["accent"].replace("#", "%23") + "'/%3E%3C/svg%3E"
    lg = str(spec.get("logo") or "")
    logo_html = f'<img src="{E(lg)}" alt="" style="height:34px;width:auto;border-radius:6px">' if lg.startswith("assets/") else "<i></i>"
    extras = ""
    if spec.get("draft"):
        extras += '<div class="draft">DESIGN PREVIEW &middot; sample content, to be replaced</div>'
    wa = re.sub(r"[^0-9]", "", str(spec.get("whatsapp", "")))
    if wa:
        extras += (f'<a class="wa" href="https://wa.me/{wa}" target="_blank" rel="noopener" aria-label="Chat on WhatsApp">'
                   '<svg width="30" height="30" viewBox="0 0 32 32" fill="#fff"><path d="M16 3C9 3 3.3 8.6 3.3 15.5c0 2.4.7 4.6 1.9 6.5L3 29l7.2-1.9c1.8 1 3.8 1.5 5.8 1.5 7 0 12.7-5.6 12.7-12.5S23 3 16 3zm0 22.9c-1.8 0-3.6-.5-5.1-1.4l-.4-.2-4.3 1.1 1.1-4.1-.3-.4a10 10 0 0 1-1.6-5.4C5.4 9.9 10.2 5.2 16 5.2s10.6 4.7 10.6 10.4S21.8 25.9 16 25.9zm5.8-7.7c-.3-.2-1.9-.9-2.2-1s-.5-.2-.7.2-.8 1-1 1.2-.4.2-.7.1a8.6 8.6 0 0 1-4.3-3.7c-.3-.6.3-.5.9-1.7.1-.2 0-.4 0-.5l-1-2.3c-.2-.6-.5-.5-.7-.5h-.6c-.2 0-.6.1-.9.4s-1.2 1.2-1.2 2.9 1.2 3.3 1.4 3.5c.2.2 2.4 3.7 5.9 5.1 2.2.9 3 .9 4.1.8.7-.1 1.9-.8 2.2-1.5s.3-1.4.2-1.5-.3-.2-.6-.4z"/></svg></a>')
    app_css = '<link rel="stylesheet" href="assets/web-app.css">' if spec.get("apps") else ""
    app_js = '<script src="assets/web-app.js" defer></script>' if spec.get("apps") else ""
    return f"""<!doctype html>
<html lang="{lang}"{rtl}>
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><meta name="description" content="{desc}">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}"><meta property="og:type" content="website">
<meta name="theme-color" content="{th['accent']}"><link rel="icon" href="{fav}">
{fonts}
<link rel="stylesheet" href="assets/style.css">{app_css}
<script type="application/ld+json">{jsonld}</script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
{PRO.topbar(spec)}
<header class="nav"><div class="wrap"><a class="brand" href="{'index.html' if multi else '#top'}">{logo_html}{brand}</a>
{PRO.search_box(spec)}<nav class="menu" aria-label="Main">{links}{ctabtn}</nav>
<div style="display:flex;gap:10px;align-items:center"><button class="tg" aria-label="Toggle light and dark">&#9680;</button><button class="burger" aria-label="Menu" aria-expanded="false">&#9776;</button></div></div></header>
<main id="main">{body}</main>
<footer><div class="wrap"><div>&copy; <span id="yr">2026</span> {foot}</div><div>{flinks}</div></div></footer>
{extras}{PRO.floating(spec)}
<script src="assets/app.js" defer></script>{app_js}
</body></html>"""


class _Check(HTMLParser):
    VOID = {"meta", "link", "img", "br", "input", "hr", "source"}

    def __init__(self):
        super().__init__()
        self.stack, self.errors, self.ids, self.hrefs = [], [], set(), []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a" and a.get("href"):
            self.hrefs.append(a["href"])
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"unexpected </{tag}>")
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
        else:
            self.stack.pop()


def check_site(folder, files):
    problems = []
    allids = {}
    for f in files:
        c = _Check()
        c.feed(open(os.path.join(folder, f), encoding="utf-8").read())
        problems += [f"{f}: {e}" for e in c.errors]
        if c.stack:
            problems.append(f"{f}: unclosed <{c.stack[-1]}>")
        allids[f] = c
    for f, c in allids.items():
        for h in c.hrefs:
            if h.startswith(("http", "mailto:", "tel:")):
                continue
            if h.startswith("#"):
                if h != "#" and h[1:] not in c.ids and h != "#top":
                    problems.append(f"{f}: link {h} has no matching section")
            elif h.split("#")[0].endswith(".html") and h.split("#")[0] not in allids:
                problems.append(f"{f}: link {h} has no page")
    return problems


def slugify(t):
    return re.sub(r"[^a-z0-9]+", "-", (t or "site").lower()).strip("-")[:40] or "site"


def _import_assets(spec, folder):
    """Any 'image' / 'file' that is a real local path (e.g. C:\\...\\logo.png) is copied into assets/img and the path rewritten."""
    imgdir = os.path.join(folder, "assets", "img")

    def walk(o):
        if isinstance(o, dict):
            for k, v in list(o.items()):
                if k in ("image", "file", "logo") and isinstance(v, str) and not v.startswith(("assets/", "http")):
                    p = v.strip().strip('"')
                    if os.path.isfile(p):
                        os.makedirs(imgdir, exist_ok=True)
                        dst = os.path.join(imgdir, re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(p)))
                        shutil.copy2(p, dst)
                        o[k] = "assets/img/" + os.path.basename(dst)
                    else:
                        o[k] = ""
                else:
                    walk(v)
        elif isinstance(o, list):
            for i in o:
                walk(i)
    walk(spec)


def build_site(spec, folder, ctx_imgs=None):
    os.makedirs(os.path.join(folder, "assets"), exist_ok=True)
    _import_assets(spec, folder)
    PRO.expand(spec)                                   # catalogue items -> own detail pages, auto mega menu
    th = theme_of(spec)
    with open(os.path.join(folder, "assets", "style.css"), "w", encoding="utf-8") as f:
        f.write(CSS % dict(th, navy=th.get('navy', th['accent'])) + PRO.CSS)
    with open(os.path.join(folder, "assets", "app.js"), "w", encoding="utf-8") as f:
        f.write(JS + PRO.JS)
    pages = spec.get("pages") or []
    if not pages:
        pages = [{"slug": "index", "title": "Home", "sections": spec.get("sections", [])}]
    pages[0]["slug"] = "index"
    multi = len(pages) > 1
    written = []
    for p in pages:
        p["slug"] = slugify(p.get("slug") or p.get("title")) if p is not pages[0] else "index"
    nav_pages = [{"slug": p["slug"], "title": p.get("title") or p["slug"].title(), "hidden": bool(p.get("hidden"))} for p in pages]
    if multi:
        nav_pages[0]["title"] = pages[0].get("title") or "Home"
    for p in pages:
        anchors = []
        for s in p.get("sections", []):
            if s.get("type") in ("features", "about", "steps", "faq", "pricing", "gallery", "projects", "certs", "offices", "clients", "careers", "app") and s.get("title"):
                s.setdefault("id", {"certs": "certifications"}.get(s["type"], s["type"]))
                anchors.append((s["id"], s.get("nav") or s["title"][:22]))
            if s.get("type") in ("contact", "offices") and not any(a == "contact" for a, _ in anchors):
                anchors.append(("contact" if s.get("type") == "contact" else s.get("id", "offices"), s.get("nav") or ("Contact" if s.get("type") == "contact" else "Offices")))
        ctx = dict(brand=spec.get("brand", "My Website"), anchors=anchors[:6], form_endpoint=spec.get("form_endpoint", ""),
                   whatsapp=spec.get("whatsapp") or (spec.get("topbar") or {}).get("whatsapp", ""),
                   phone=(spec.get("topbar") or {}).get("phone", ""), quote_page=spec.get("_quote_page", ""), **(ctx_imgs or {}))
        page_html = render_page(spec, p, ctx, nav_pages, multi)
        name = "index.html" if p["slug"] == "index" else p["slug"] + ".html"
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(page_html)
        written.append(name)
    with open(os.path.join(folder, "robots.txt"), "w") as f:
        f.write("User-agent: *\nAllow: /\n")
    with open(os.path.join(folder, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
                "".join(f"<url><loc>https://YOUR-DOMAIN/{n}</loc></url>\n" for n in written) + "</urlset>\n")
    with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8") as f:
        f.write("Open index.html with a double-click.\nTo put it online FREE: drag this folder onto https://app.netlify.com/drop, or use Cloudflare Pages / GitHub Pages.\n"
                "Before publishing: replace YOUR-DOMAIN in sitemap.xml, check every text, price, phone number and the contact email.\n"
                "The contact form opens the visitor's email program (mailto) - it does not store anything.\n"
                "To change the site later ask SuperAI: edit website <name> ... (content is in spec.json).\n")
    with open(os.path.join(folder, "spec.json"), "w", encoding="utf-8") as f:
        json.dump({**spec, "pages": [p for p in pages if not p.get("_gen")]}, f, ensure_ascii=False, indent=1)   # detail pages are rebuilt
    if spec.get("search"):
        with open(os.path.join(folder, "search.json"), "w", encoding="utf-8") as f:
            json.dump(PRO.search_index(spec, written), f, ensure_ascii=False)
    if spec.get("apps"):                                   # software inside: api.php + admin panel + widgets
        from tools import web_apps
        web_apps.write_backend(spec, folder)
    problems = check_site(folder, written)
    return written, problems


# ------------------------------------------------------------------ AI part: words as JSON
SCHEMA_HELP = """Return ONLY one JSON object (no markdown, no comments) like:
{"brand":"Name","tagline":"short line","description":"<=155 chars meta description","lang":"en","style":"modern-dark|clean-light|luxury|corporate|nature|playful",
 "nav_cta":{"text":"Contact","link":"#contact"},"footer":"Name. All rights reserved.",
 "pages":[{"slug":"index","title":"Home","sections":[
  {"type":"hero","eyebrow":"optional","title":"strong headline (<=9 words)","subtitle":"1-2 sentences","cta":"Button","cta_link":"#contact","cta2":"Learn more","cta2_link":"#features"},
  {"type":"features","eyebrow":"","title":"","subtitle":"","items":[{"icon":"emoji","title":"","text":""}]},
  {"type":"about","title":"","text":["paragraph"],"bullets":["",""]},
  {"type":"steps","title":"How it works","items":[{"title":"","text":""}]},
  {"type":"faq","title":"Questions","items":[{"q":"","a":""}]},
  {"type":"cta","title":"","subtitle":"","cta":"","cta_link":"#contact"},
  {"type":"contact","title":"Get in touch","subtitle":"","email":"ONLY if the user gave one","phone":"ONLY if given","address":"ONLY if given"}]}]}
Corporate / contractor section types:
  {"type":"hero_slider","slides":[{"eyebrow":"","title":"short tagline","subtitle":"","cta":"Let us talk","cta_link":"#contact"}]}  (2-4 slides, replaces hero)
  {"type":"pagehead","crumb":"About us","title":"The Company","subtitle":"one line"}  (top banner of every INNER page)
  {"type":"projects","title":"Project portfolio","more":"View all projects","more_link":"projects.html","items":[{"title":"","client":"","value":"","location":"","year":"","status":"Ongoing|Completed","scope":""}]}
  {"type":"certs","title":"","items":[{"icon":"emoji","title":"ISO 9001","text":""}]}   {"type":"clients","title":"","items":["Client name"]}
  {"type":"offices","title":"Our offices","items":[{"title":"Dubai","address":"","phone":"","email":""}]}   {"type":"careers","title":"Careers","email":"","items":[{"title":"Role","text":""}]}
  {"type":"download","title":"Company profile","subtitle":"","file":"path of a PDF the user gave"}   {"type":"video","title":"Time-lapse","url":"YouTube link the user gave"}
Menu with dropdowns (optional, multi-page): "menu":[{"title":"Home","slug":"index"},{"title":"About","children":[{"title":"The Company","slug":"about"},{"title":"Vision","slug":"vision"}]},{"title":"Projects","slug":"projects"},{"title":"Contact","slug":"contact"}]
Set "style":"construction" for contractors / engineering / real estate. Items in projects, certs, clients, offices are shown ONLY if the user gave them in the brief (project names, clients, values, certificates, addresses): never make them up.
Optional section types: stats (ONLY with real numbers the user gave), pricing (ONLY if prices were given: plans[{name,price,period,features[],highlight}]), gallery(items[{title}]), text.
For a multi-page site add more pages with slug/title/sections (e.g. services, about, contact).
""" + PRO.SCHEMA

SYS = ("You are a world-class brand strategist, UX writer and web designer. You write clear, specific, persuasive website copy that fits the business. "
       "RULES: never invent customer reviews, awards, statistics, prices, addresses, phone numbers, emails or certifications - leave those out unless the user gave them. "
       "No lorem ipsum, no filler. Headlines short and concrete. Write in the language of the brief (Urdu in Urdu script, lang 'ur'). " + SCHEMA_HELP)


CORP_GUIDE = ("STRUCTURE FOR A CORPORATE / CONTRACTOR SITE (multi-page): "
              "Home = hero_slider (3 taglines) + about (intro, 'More about us') + projects (featured, 'View all projects') + certs + gallery or clients + cta + offices/contact. "
              "Inner pages each START with a pagehead: about (company, vision & mission, people, social commitment), services (features), policies (text: quality, health & safety, environment), "
              "projects (projects), clients (clients), careers (careers), contact (offices + contact). Add a 'menu' with an About dropdown and a Policies dropdown. nav_cta = Contact / Let's talk.")


def study_site(url):
    """Read ONLY the structure of a reference site (menu words + headings) to learn its layout. Text, images and claims are never copied."""
    import urllib.request
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 SuperAI"})
        raw = urllib.request.urlopen(req, timeout=20).read(600000).decode("utf-8", "ignore")
    except Exception as e:
        return "", f"(could not read the reference site: {type(e).__name__})"

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.cur, self.nav, self.h, self.in_nav, self.buf = None, [], [], 0, ""

        def handle_starttag(self, tag, a):
            if tag == "nav":
                self.in_nav += 1
            if tag in ("h1", "h2", "h3", "a"):
                self.cur, self.buf = tag, ""

        def handle_endtag(self, tag):
            if tag == "nav":
                self.in_nav = max(0, self.in_nav - 1)
            if tag == self.cur:
                t = " ".join(self.buf.split())[:70]
                if t and tag == "a" and self.in_nav and t not in self.nav:
                    self.nav.append(t)
                elif t and tag in ("h1", "h2", "h3") and t not in self.h:
                    self.h.append(f"{tag}:{t}")
                self.cur = None

        def handle_data(self, d):
            if self.cur:
                self.buf += d
    p = P()
    try:
        p.feed(raw)
    except Exception:
        pass
    return ("Reference site structure (layout inspiration ONLY - write completely original copy, do not reuse its wording, names, numbers or claims):\n"
            "Menu: " + " | ".join(p.nav[:25]) + "\nHeadings in order: " + " ; ".join(p.h[:30])), ""


def _ask(system, user, retries=1):
    from core.config import config
    from core.llm import OllamaProvider
    prov = OllamaProvider(config.get("local_model") or "aibrain", think=False)
    last = ""
    for k in range(retries + 1):
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user if k == 0 else user + "\n\nYour last answer was not valid JSON. Return ONLY the JSON object."}]
        out = prov.chat(msgs, temperature=0.5)["content"]
        last = out
        j = _extract_json(out)
        if j is not None:
            return j
    raise ValueError("The AI did not return valid JSON: " + last[:200])


def _extract_json(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    s = m.group(0)
    for cand in (s, re.sub(r",\s*([}\]])", r"\1", s)):
        try:
            return json.loads(cand)
        except Exception:
            pass
    return None


def _in(text, brief):
    t = re.sub(r"\s+", " ", str(text or "")).strip().lower()
    return bool(t) and t in re.sub(r"\s+", " ", brief).lower()


GROUNDED = {"projects": ("title", "client", "value", "location", "year", "status", "scope"), "certs": ("title",),
            "clients": (), "offices": ("address", "phone", "email"), "careers": ()}


def sanitize(spec, brief):
    """Remove things that must not be invented."""
    has_digits = bool(re.search(r"\d", brief))
    for p in spec.get("pages", []) or []:
        for s in p.get("sections", []):
            t = s.get("type")
            if t == "projects":
                items = []
                for it in s.get("items") or []:
                    if not _in(it.get("title"), brief):
                        continue                                      # project names must come from the user
                    for k in ("client", "value", "location", "year", "status", "scope"):
                        if it.get(k) and not _in(it[k], brief):
                            it.pop(k)
                    items.append(it)
                s["items"] = items
            elif t == "certs":
                s["items"] = [i for i in (s.get("items") or []) if _in(i.get("title"), brief)]
            elif t == "clients":
                s["items"] = [i for i in (s.get("items") or []) if _in(i if isinstance(i, str) else i.get("title"), brief)]
            elif t == "offices":
                items = []
                for o in s.get("items") or []:
                    for k in ("address", "phone", "email"):
                        if o.get(k) and not _in(o[k], brief):
                            o.pop(k)
                    if o.get("address") or o.get("phone") or o.get("email"):
                        items.append(o)
                s["items"] = items
            elif t == "careers":
                if not re.search(r"career|job|hiring|vacanc|recruit", brief.lower()):
                    s["items"] = []
        p["sections"] = [s for s in p.get("sections", []) if s.get("type") not in GROUNDED or s.get("items")]
    for p in spec.get("pages", []) or []:
        for s in p.get("sections", []):
            if s.get("type") == "hero_slider":
                pass
    spec = PRO.sanitize(spec, brief)
    return _sanitize_base(spec, brief, has_digits)


def _sanitize_base(spec, brief, has_digits):
    for p in spec.get("pages", []) or []:
        keep = []
        for s in p.get("sections", []):
            t = s.get("type")
            if t == "stats" and not has_digits:
                continue
            if t == "pricing" and not re.search(r"price|pricing|plan|\$|aed|usd|eur|rs\.?\b|per month|monthly", brief.lower()):
                continue
            if t == "contact":
                for k in ("email", "phone", "address"):
                    v = str(s.get(k, ""))
                    if v and v not in brief and not (k == "email" and "@" in brief and v.lower() in brief.lower()):
                        s.pop(k, None)
            keep.append(s)
        p["sections"] = keep
    return spec


def fallback_spec(brief, name, style):
    brand = name or "My Website"
    return {"brand": brand, "tagline": brief[:90], "description": brief[:155], "lang": "en", "style": style or "modern-dark",
            "pages": [{"slug": "index", "title": "Home", "sections": [
                {"type": "hero", "title": brand, "subtitle": brief[:200], "cta": "Contact us", "cta_link": "#contact"},
                {"type": "about", "title": "About", "text": [brief]},
                {"type": "contact", "title": "Get in touch", "subtitle": "We would love to hear from you."}]}]}


def _images(folder, spec, want):
    """Optional hero / about pictures from the local SDXL (same engine as make_image)."""
    out = {}
    if not want:
        return out, ""
    try:
        from tools import image_gen as G
        if not G.local_ready():
            return out, "Pictures skipped: local picture model not installed (Install_ImageAI.bat)."
        os.makedirs(os.path.join(folder, "assets"), exist_ok=True)
        stamp = int(time.time())
        hero = os.path.join(folder, "assets", "hero.jpg")
        about = os.path.join(folder, "assets", "about.jpg")
        w, h, _ = G.SIZES["wide"]
        topic = spec.get("description") or spec.get("tagline") or spec.get("brand")
        prompts = [f"professional website hero photograph for: {topic}. clean composition, soft natural light, no text, no logos",
                   f"professional lifestyle photograph related to: {topic}. detailed, natural light, no text"]
        tmp = [hero + ".png", about + ".png"]
        G._local_batch(G._enrich(prompts[0]), w, h, [tmp[0]], [stamp % 99999])
        G._local_batch(G._enrich(prompts[1]), w, h, [tmp[1]], [(stamp + 1) % 99999])
        from PIL import Image
        for t, d in zip(tmp, (hero, about)):
            Image.open(t).convert("RGB").resize((1200, 900)).save(d, quality=84, optimize=True)
            os.remove(t)
        out = {"hero_img": "assets/hero.jpg", "about_img": "assets/about.jpg"}
        return out, "Pictures are AI-generated (say so if you publish)."
    except Exception as e:
        return {}, f"Pictures skipped: {type(e).__name__}: {str(e)[:150]}"


def _say(t):
    try:
        from core.runtime import runtime
        runtime.emit("progress", t)
    except Exception:
        pass


def _zip(folder):
    z = folder + ".zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, fs in os.walk(folder):
            dirs[:] = [d for d in dirs if not re.match(r"data_[0-9a-f]+$", d) and d != ".history"]   # local test data / versions
            for f in fs:
                p = os.path.join(root, f)
                zf.write(p, os.path.relpath(p, os.path.dirname(folder)))
    return z


@tool("BUILD A COMPLETE WEBSITE (static HTML/CSS/JS, responsive, modern design, dark/light, SEO) from an idea: 'make a website for ...'. "
      "Saves it in data\\websites\\<name>\\ with a zip and opens it. Give the business, goal, audience and any REAL facts (email, phone, prices, address) in the brief - "
      "the AI never invents those. Use edit_website afterwards to change it.",
      {"brief": ("string", "what the website is for + real details (name, services, email, phone, prices, language)"),
       "name": ("string", "short site/brand name (optional)"),
       "style": ("string", "modern-dark | clean-light | luxury | corporate | nature | playful (optional, AI picks)"),
       "multipage": ("boolean", "true = several pages (home, services, about, contact); default one long page"),
       "images": ("boolean", "true = also make AI pictures for hero/about with the local picture model (slower, default false)"),
       "reference_url": ("string", "optional: a website whose STRUCTURE/layout should be imitated (its text and images are never copied)"),
       "kind": ("string", "auto | pro (BIG professional company / shop / services site: top bar, search, mega menu, picture slider, animated counters, category tiles, service catalogue with a detail page per service, branches with map, WhatsApp order buttons) | corporate (company/contractor site with slider, projects, certificates, offices, dropdown menu) | landing"),
       "software": ("string", "auto = add working software parts the business needs (booking, shop + orders, quotes, careers + CV, support tickets, "
                              "blog, portfolio, newsletter, tracking, admin panel); none = only the website; or a list like 'booking, shop'")})
def make_website(brief, name="", style="", multipage=False, images=False, reference_url="", kind="auto", software="auto"):
    brief = (brief or "").strip()
    if not brief:
        return "Tell me what the website is for."
    t0 = time.time()
    try:
        _say("🌐 Website Studio: planning the content...")
        pro = (kind or "auto").lower() in ("pro", "professional", "big", "catalog", "retail") or bool(re.search(
            r"\b(branches|catalogu?e|mega menu|many services|online store|print|retail|showroom|outlets|like descoonline|professional website)\b", brief.lower()))
        corp = not pro and ((kind or "auto").lower() == "corporate" or bool(reference_url) or bool(re.search(r"contract|construction|engineering|real estate|developer|company profile|corporate|manufactur", brief.lower())))
        ref, refnote = (study_site(reference_url) if reference_url else ("", ""))
        if corp or pro:
            multipage = True
            style = style or "construction" if re.search(r"contract|construction|engineering|real estate|developer", brief.lower()) else style
        user = f"Brief from the client:\n{brief}\n\nBrand name: {name or '(choose a fitting one)'}\nStyle wish: {style or '(choose the best fit)'}\n" + \
               (PRO.GUIDE if pro else "Make a MULTI-PAGE site (home + 3 more pages)." if multipage and not corp else "Make ONE long landing page with 6-8 sections." if not corp else CORP_GUIDE) + (("\n" + ref) if ref else "")
        try:
            spec = _ask(SYS, user, retries=2)
        except Exception as e:
            spec = fallback_spec(brief, name, style)
            note_ai = f" (The AI content step failed, so I built a simple base: {str(e)[:120]})"
        else:
            note_ai = ""
        if name:
            spec["brand"] = name
        if style:
            spec["style"] = style
        spec = sanitize(spec, brief)
        soft = ""
        if (software or "auto").lower() not in ("none", "no", "off", "false"):
            from tools import web_apps
            mods = web_apps.parse_modules(software, brief)
            if len(mods) > 1 or (software or "auto").lower() != "auto":
                spec = web_apps.attach(spec, mods)
                soft = mods
        slug = slugify(spec.get("brand") or name)
        folder = os.path.join(OUT, slug)
        if os.path.exists(folder):
            folder += "-" + time.strftime("%H%M%S")
        os.makedirs(folder, exist_ok=True)
        _say("🌐 Website Studio: painting pictures..." if images else "🌐 Website Studio: building pages...")
        imgs, imsg = _images(folder, spec, images)
        if images and pro:
            imsg = (imsg + " " + PRO.make_images(folder, PRO.expand(spec), say=_say)).strip()
        written, problems = build_site(spec, folder, imgs)
        z = _zip(folder)
        try:
            os.startfile(os.path.join(folder, "index.html"))
        except Exception:
            pass
    except Exception as e:
        return f"I could NOT build the website. Tell Rehan this exact error (do not guess): {type(e).__name__}: {str(e)[:300]}"
    chk = "Self-check: all pages closed correctly, every link resolves." if not problems else "Self-check found: " + "; ".join(problems[:6])
    if soft:
        from tools import web_apps
        lf = web_apps.login_file(folder)
        login = open(lf, encoding="utf-8").read() if os.path.exists(lf) else ""
        pw = re.search(r"Password: (\S+)", login)
        chk += (f" SOFTWARE INSIDE: {', '.join(soft)} + admin panel (admin/, login in {lf}"
                + (f", password {pw.group(1)}" if pw else "") + f"). Booking/orders/forms need PHP: use test_website name='{os.path.basename(folder)}' "
                "to try it on this PC, website_hosting_package to upload. Change parts with add_website_software.")
    return (f"Website built: {folder}\\index.html  ({len(written)} page(s): {', '.join(written)}), zip: {z}. Style: {pick_theme(spec.get('style'))}. {chk} "
            f"{imsg}{note_ai} " + ("Read every text and fact before publishing. " if soft else "It is a static site: read every text and fact before publishing; contact form uses the visitor's email program. ") +
            f"Take {int(time.time() - t0)} s. To change it: edit_website name='{os.path.basename(folder)}'.")


@tool("CHANGE a website made by make_website (shorter hero, add FAQ, new colors style, another page, translate to Urdu ...). Rebuilds it in seconds.",
      {"name": ("string", "the website folder name (as returned by make_website)"),
       "change": ("string", "what to change, in plain words")})
def edit_website(name, change):
    folder = os.path.join(OUT, (name or "").strip())
    sp = os.path.join(folder, "spec.json")
    if not os.path.exists(sp):
        have = [d for d in os.listdir(OUT)] if os.path.isdir(OUT) else []
        return f"No website named '{name}'. Existing: {', '.join(have) or 'none'}."
    try:
        spec = json.load(open(sp, encoding="utf-8"))
        new = _ask(SYS + "\nYou are EDITING an existing site. Return the COMPLETE updated JSON (same structure), changing only what was asked.",
                   f"Current site JSON:\n{json.dumps({**spec, 'pages': [p for p in spec.get('pages', []) if not p.get('_gen')]}, ensure_ascii=False)}\n\nChange requested: {change}")
        new = sanitize(new, json.dumps(spec, ensure_ascii=False) + " " + change)
        if spec.get("apps"):                                  # keep the software parts (booking, shop ...)
            from tools import web_apps
            new = web_apps.preserve(spec, new)
        ctx = {}
        if os.path.exists(os.path.join(folder, "assets", "hero.jpg")):
            ctx = {"hero_img": "assets/hero.jpg", "about_img": "assets/about.jpg"}
        written, problems = build_site(new, folder, ctx)
        _zip(folder)
        try:
            os.startfile(os.path.join(folder, "index.html"))
        except Exception:
            pass
    except Exception as e:
        return f"I could NOT change the website. Tell Rehan this exact error: {type(e).__name__}: {str(e)[:300]}"
    return f"Website updated: {folder}\\index.html. " + ("Self-check OK." if not problems else "Self-check found: " + "; ".join(problems[:5]))
