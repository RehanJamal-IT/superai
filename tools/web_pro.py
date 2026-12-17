"""
WEB PRO KIT - professional "big company" website parts for Website Studio (like large retail / service brands):

  Header   : top bar (phone, 24/7 text, WhatsApp, e-mail), live SEARCH box, MEGA MENU (columns of services, can be built
             automatically from the catalogue), sticky header that shrinks, scroll progress bar, back-to-top button
  Sections : slider_img (full-width picture slider: arrows, dots, swipe, autoplay, Ken-Burns zoom, separate mobile picture)
             statcards (icon cards, numbers count up)      promo (offer strip with button)
             tiles (category tiles with picture + hover zoom)
             catalog (services / products grid with category filter -> every item gets its OWN DETAIL PAGE:
                      gallery, description, features, options, FAQ, WhatsApp order / quote / call buttons, related items)
             banners (2 promo pictures)  branches (locations with city filter, "near me", directions, call)
             logos (moving logo / name strip)  mapblock (map + text + buttons)  linkcols (link columns before the footer)
  Floating : WhatsApp + call + location buttons
  Motion   : reveal on scroll (up / zoom / left / right), staggered cards, counters, image fade-in, hover lifts.
             All plain JavaScript (no libraries, fast), respects "reduce motion".

Facts rule (same as Website Studio): numbers, addresses, phones and prices appear ONLY if the user gave them.
"""
import html as _h
import json
import os
import re
import time

E = lambda s: _h.escape(str(s if s is not None else ""), quote=True)
PRO_TYPES = ("slider_img", "statcards", "promo", "tiles", "catalog", "svcdetail", "banners", "branches", "logos", "mapblock", "linkcols")
GRAD = ["linear-gradient(135deg,var(--accent),var(--accent2))", "linear-gradient(135deg,var(--accent2),var(--accent))",
        "linear-gradient(160deg,var(--navy,var(--accent)),var(--accent))", "linear-gradient(120deg,var(--accent),var(--navy,var(--accent2)))"]


def slug(t):
    s = re.sub(r"[^a-z0-9]+", "-", str(t or "").lower()).strip("-")
    return s[:60] or "item"


def _img(src, alt="", cls="", eager=False):
    src = str(src or "")
    if not (src.startswith("assets/") or src.startswith("uploads/") or src.startswith("http")):
        return ""
    return f'<img class="{cls}" src="{E(src)}" alt="{E(alt)}"{"" if eager else " loading=lazy"} decoding="async">'


def _ph(i, icon=""):
    """Placeholder when there is no picture: brand gradient + icon."""
    return f'<div class="px-ph" style="background:{GRAD[i % len(GRAD)]}"><span>{E(icon or "")}</span></div>'


def _head(s, center=True):
    t = str(s.get("title") or "")
    hl = str(s.get("highlight") or "")
    if hl and hl in t:
        t_html = E(t).replace(E(hl), f'<span class="hl">{E(hl)}</span>', 1)
    else:
        t_html = E(t)
    eb = f'<span class="eyebrow">{E(s.get("eyebrow"))}</span>' if s.get("eyebrow") else ""
    h = f'<h2 class="px-h">{t_html}</h2>' if t else ""
    p = f'<p>{E(s.get("subtitle"))}</p>' if s.get("subtitle") else ""
    return f'<div class="head rv{"" if center else " left"}">{eb}{h}{p}</div>' if (h or p) else ""


def _href(link):
    link = str(link or "")
    if not link:
        return "#"
    if link.startswith(("http", "#", "mailto:", "tel:", "https://wa.me")):
        return link
    return link if link.endswith(".html") or "#" in link else link + ".html"


def wa_link(number, text=""):
    n = re.sub(r"[^0-9]", "", str(number or ""))
    if not n:
        return ""
    return f"https://wa.me/{n}" + (f"?text={_h.escape(_urlq(text))}" if text else "")


def _urlq(t):
    import urllib.parse
    return urllib.parse.quote(str(t))


# =========================================================================== sections
def sec_slider_img(s, ctx):
    slides = (s.get("slides") or [])[:8]
    if not slides:
        return ""
    out, dots = "", ""
    for i, sl in enumerate(slides):
        img = str(sl.get("image") or "")
        mob = str(sl.get("image_mobile") or "")
        pic = ""
        if img.startswith(("assets/", "uploads/", "http")):
            pic = (f'<picture>{f"<source media=(max-width:700px) srcset={E(mob)}>" if mob.startswith(("assets/", "uploads/", "http")) else ""}'
                   f'{_img(img, sl.get("title", ""), "kb", eager=(i == 0))}</picture>')
        else:
            pic = f'<div class="kb px-grad" style="background:{GRAD[i % len(GRAD)]}"></div>'
        txt = ""
        if sl.get("title") or sl.get("subtitle"):
            btn = f'<a class="btn p" href="{E(_href(sl.get("link") or sl.get("cta_link") or "#contact"))}">{E(sl.get("cta") or "Learn more")}</a>' if (sl.get("cta") or sl.get("link")) else ""
            txt = (f'<div class="px-cap{" dark" if sl.get("dark_text") else ""}"><div class="wrap">'
                   f'{f"<span class=eyebrow>{E(sl.get(chr(101)+chr(121)+chr(101)+chr(98)+chr(114)+chr(111)+chr(119)))}</span>" if sl.get("eyebrow") else ""}'
                   f'<h2>{E(sl.get("title", ""))}</h2>{f"<p>{E(sl.get(chr(115)+chr(117)+chr(98)+chr(116)+chr(105)+chr(116)+chr(108)+chr(101)))}</p>" if sl.get("subtitle") else ""}{btn}</div></div>')
        wrap_a = (f'<a class="px-slink" href="{E(_href(sl.get("link")))}" aria-label="{E(sl.get("title") or "Open")}"></a>'
                  if sl.get("link") and not txt else "")
        out += f'<div class="px-slide{" on" if i == 0 else ""}">{pic}{txt}{wrap_a}</div>'
        dots += f'<button aria-label="Slide {i + 1}"{" class=on" if i == 0 else ""}></button>'
    ctl = (f'<button class="px-arr prev" aria-label="Previous">&#10094;</button><button class="px-arr next" aria-label="Next">&#10095;</button>'
           f'<div class="px-dots">{dots}</div>') if len(slides) > 1 else ""
    style = "tall" if s.get("tall") else ""
    return f'<section class="px-slider {style}" id="{E(s.get("id", "slider"))}" aria-roledescription="carousel">{out}{ctl}</section>'


def _num(v):
    m = re.match(r"^\s*([^\d]*)([\d][\d,.]*)(.*)$", str(v or ""))
    if not m:
        return None
    try:
        return m.group(1), float(m.group(2).replace(",", "")), m.group(3)
    except ValueError:
        return None


def sec_statcards(s, ctx):
    items = ""
    for i, it in enumerate((s.get("items") or [])[:6]):
        v = str(it.get("value") or "")
        n = _num(v)
        year = bool(re.fullmatch(r"(19|20)\d\d", v.strip()))           # "2005" must not count up as "2,005"
        val = (f'<b data-n="{n[1]:g}" data-p="{E(n[0])}" data-s="{E(n[2])}">{E(v)}</b>' if n and n[1] < 1e9 and not year and "," not in v and "/" not in v
               else f"<b>{E(v)}</b>")
        items += (f'<div class="px-stat rv" data-anim="up"><div class="px-ico">{E(it.get("icon") or "★")}</div>{val}'
                  f'<span>{E(it.get("label", ""))}</span>{f"<small>{E(it.get(chr(116)+chr(101)+chr(120)+chr(116)))}</small>" if it.get("text") else ""}</div>')
    if not items:
        return ""
    return f'<section class="px-tight" id="{E(s.get("id", "highlights"))}"><div class="wrap">{_head(s)}<div class="px-stats stagger">{items}</div></div></section>'


def sec_promo(s, ctx):
    btn = f'<a class="btn p" href="{E(_href(s.get("link") or "#contact"))}">{E(s.get("cta") or "Learn more")} &rsaquo;</a>' if (s.get("cta") or s.get("link")) else ""
    return (f'<section class="px-tight"><div class="wrap"><div class="px-promo rv" data-anim="zoom"><div class="px-ico">{E(s.get("icon") or "🎁")}</div>'
            f'<div class="px-pt">{f"<span class=px-lab>{E(s.get(chr(108)+chr(97)+chr(98)+chr(101)+chr(108)))}</span>" if s.get("label") else ""}'
            f'<h3>{E(s.get("title", ""))}</h3>{f"<p>{E(s.get(chr(116)+chr(101)+chr(120)+chr(116)))}</p>" if s.get("text") else ""}</div>{btn}</div></div></section>')


def sec_tiles(s, ctx):
    items = ""
    for i, it in enumerate((s.get("items") or [])[:12]):
        pic = _img(it.get("image"), it.get("title", "")) or _ph(i, it.get("icon"))
        items += (f'<a class="px-tile rv" data-anim="up" href="{E(_href(it.get("link") or "#"))}">{pic}'
                  f'<div class="px-tc"><h3>{E(it.get("title", ""))}</h3>{f"<p>{E(it.get(chr(116)+chr(101)+chr(120)+chr(116)))}</p>" if it.get("text") else ""}'
                  f'<span class="px-go">&rarr;</span></div></a>')
    if not items:
        return ""
    cols = max(2, min(4, int(s.get("columns") or 4)))
    return (f'<section id="{E(s.get("id", "categories"))}"{" class=alt" if s.get("alt") else ""}><div class="wrap">{_head(s)}'
            f'<div class="px-tiles c{cols} stagger">{items}</div></div></section>')


def _card(it, i, more="View details"):
    pic = _img(it.get("image"), it.get("title", "")) or _ph(i, it.get("icon"))
    price = f'<span class="px-price">{E(it.get("price"))}</span>' if it.get("price") else ""
    href = f'service-{E(it.get("slug") or slug(it.get("title")))}.html'
    return (f'<a class="px-card rv" data-anim="up" data-cat="{E(it.get("category", ""))}" href="{href}"><div class="px-pic">{pic}</div>'
            f'<div class="px-cb">{f"<span class=px-cat>{E(it.get(chr(99)+chr(97)+chr(116)+chr(101)+chr(103)+chr(111)+chr(114)+chr(121)))}</span>" if it.get("category") else ""}'
            f'<h3>{E(it.get("title", ""))}</h3><p>{E(str(it.get("short") or it.get("text") or "")[:120])}</p>'
            f'<div class="px-cf">{price}<span class="px-more">{E(more)} &rarr;</span></div></div></a>')


def sec_catalog(s, ctx):
    items = (s.get("items") or [])[:120]
    if not items:
        return ""
    cats = []
    for it in items:
        c = it.get("category")
        if c and c not in cats:
            cats.append(c)
    chips = ""
    if len(cats) > 1 and s.get("filter", True):
        chips = '<div class="px-chips"><button class="on" data-f="">All</button>' + "".join(f'<button data-f="{E(c)}">{E(c)}</button>' for c in cats) + "</div>"
    limit = int(s.get("limit") or 0)
    cards = "".join(_card(it, i, s.get("more", "View details")) for i, it in enumerate(items[:limit] if limit else items))
    allbtn = (f'<div class="px-center"><a class="btn s" href="{E(_href(s.get("all_link")))}">{E(s.get("all_text") or "View all")} &rarr;</a></div>'
              if s.get("all_link") else "")
    return (f'<section id="{E(s.get("id", "services"))}"{" class=alt" if s.get("alt") else ""}><div class="wrap">{_head(s)}{chips}'
            f'<div class="px-cards stagger">{cards}</div>{allbtn}</div></section>')


def sec_svcdetail(s, ctx):
    it = s.get("item") or {}
    brand = ctx.get("brand", "")
    imgs = [x for x in ([it.get("image")] + list(it.get("gallery") or [])) if str(x or "").startswith(("assets/", "uploads/", "http"))]
    if imgs:
        thumbs = "".join(f'<button class="px-th{" on" if i == 0 else ""}" data-src="{E(x)}">{_img(x, "")}</button>' for i, x in enumerate(imgs[:8])) if len(imgs) > 1 else ""
        gal = f'<div class="px-gal"><div class="px-main">{_img(imgs[0], it.get("title", ""), "", True)}</div><div class="px-thumbs">{thumbs}</div></div>'
    else:
        gal = f'<div class="px-gal"><div class="px-main">{_ph(0, it.get("icon") or "✦")}</div></div>'
    feats = "".join(f"<li>{E(f)}</li>" for f in (it.get("features") or [])[:12])
    opts = "".join(f'<tr><th>{E(o.get("name"))}</th><td>{E(o.get("value"))}</td></tr>' for o in (it.get("options") or [])[:15] if o.get("name"))
    wa = ctx.get("whatsapp", "")
    btns = ""
    if wa:
        btns += f'<a class="btn p" target="_blank" rel="noopener" href="{E(wa_link(wa, "Hello " + brand + ", I am interested in: " + it.get("title", "")))}">Order on WhatsApp</a>'
    if ctx.get("quote_page"):
        btns += f'<a class="btn {"s" if wa else "p"}" href="{E(ctx["quote_page"])}">Get a quote</a>'
    elif not wa:
        btns += f'<a class="btn p" href="index.html#contact">Ask about this</a>'
    if ctx.get("phone"):
        btns += f'<a class="btn s" href="tel:{E(re.sub(r"[^+0-9]", "", ctx["phone"]))}">Call us</a>'
    price = f'<p class="px-bigprice">{E(it.get("price"))}</p>' if it.get("price") else ""
    desc = "".join(f"<p>{E(p)}</p>" for p in (it.get("description") if isinstance(it.get("description"), list) else [it.get("description") or ""]) if p)
    faq = "".join(f'<details><summary>{E(q.get("q"))}</summary><p>{E(q.get("a"))}</p></details>' for q in (it.get("faq") or [])[:8] if q.get("q"))
    return (f'<section class="px-svc"><div class="wrap"><div class="px-svcgrid">{gal}<div class="px-info rv" data-anim="right">'
            f'{f"<span class=px-cat>{E(it.get(chr(99)+chr(97)+chr(116)+chr(101)+chr(103)+chr(111)+chr(114)+chr(121)))}</span>" if it.get("category") else ""}'
            f'<h1>{E(it.get("title", ""))}</h1><p class="lead">{E(it.get("short", ""))}</p>{price}'
            f'{f"<ul class=tick>{feats}</ul>" if feats else ""}<div class="cta-row">{btns}</div>'
            f'{f"<table class=px-opts>{opts}</table>" if opts else ""}</div></div>'
            f'{f"<div class=px-desc>{desc}</div>" if desc else ""}{f"<div class=px-faq><h2>Questions</h2>{faq}</div>" if faq else ""}</div></section>')


def sec_banners(s, ctx):
    items = ""
    for i, it in enumerate((s.get("items") or [])[:3]):
        pic = _img(it.get("image"), it.get("title", "")) or _ph(i + 1, it.get("icon"))
        cap = f'<div class="px-bc"><h3>{E(it.get("title", ""))}</h3>{f"<p>{E(it.get(chr(116)+chr(101)+chr(120)+chr(116)))}</p>" if it.get("text") else ""}{f"<span class=btn>{E(it.get(chr(99)+chr(116)+chr(97)))}</span>" if it.get("cta") else ""}</div>' if it.get("title") else ""
        items += f'<a class="px-banner rv" data-anim="zoom" href="{E(_href(it.get("link") or "#"))}">{pic}{cap}</a>'
    return f'<section class="px-tight"><div class="wrap">{_head(s)}<div class="px-banners">{items}</div></div></section>' if items else ""


def sec_branches(s, ctx):
    items = (s.get("items") or [])[:200]
    if not items:
        return ""
    cities = []
    for b in items:
        if b.get("city") and b["city"] not in cities:
            cities.append(b["city"])
    chips = ('<div class="px-chips"><button class="on" data-f="">All</button>' + "".join(f'<button data-f="{E(c)}">{E(c)}</button>' for c in cities) +
             '<button class="px-near" type="button">&#128205; Near me</button></div>') if len(items) > 1 else ""
    cards = ""
    for b in items:
        q = b.get("map") or ", ".join(x for x in (b.get("name"), b.get("address"), b.get("city")) if x)
        geo = f' data-lat="{E(b.get("lat"))}" data-lng="{E(b.get("lng"))}"' if b.get("lat") and b.get("lng") else ""
        tel = re.sub(r"[^+0-9]", "", str(b.get("phone") or ""))
        cards += (f'<div class="px-branch rv" data-anim="up" data-cat="{E(b.get("city", ""))}"{geo}><h3>{E(b.get("name", ""))}</h3>'
                  f'{f"<p>&#128205; {E(b.get(chr(97)+chr(100)+chr(100)+chr(114)+chr(101)+chr(115)+chr(115)))}</p>" if b.get("address") else ""}'
                  f'{f"<p>&#128339; {E(b.get(chr(104)+chr(111)+chr(117)+chr(114)+chr(115)))}</p>" if b.get("hours") else ""}'
                  f'<div class="px-bb"><a class="btn s" target="_blank" rel="noopener" href="https://www.google.com/maps/search/?api=1&query={E(_urlq(q))}">Directions</a>'
                  f'{f"<a class=btn href=tel:{E(tel)}>Call</a>" if tel else ""}</div></div>')
    return (f'<section id="{E(s.get("id", "locations"))}"{" class=alt" if s.get("alt") else ""}><div class="wrap">{_head(s)}{chips}'
            f'<div class="px-branches stagger">{cards}</div></div></section>')


def sec_logos(s, ctx):
    items = (s.get("items") or [])[:40]
    if not items:
        return ""
    one = "".join((f'<span class="px-logo">{_img(x.get("image"), x.get("title", ""))}</span>' if isinstance(x, dict) and _img(x.get("image"))
                   else f'<span class="px-logo t">{E(x.get("title") if isinstance(x, dict) else x)}</span>') for x in items)
    return f'<section class="px-tight" id="{E(s.get("id", "clients"))}"><div class="wrap">{_head(s)}</div><div class="px-marquee"><div class="px-track">{one}{one}</div></div></section>'


def sec_mapblock(s, ctx):
    q = s.get("map_query") or s.get("address") or ""
    m = (f'<iframe class="px-map" loading="lazy" referrerpolicy="no-referrer-when-downgrade" title="Map" '
         f'src="https://www.google.com/maps?q={E(_urlq(q))}&output=embed"></iframe>') if q else (_img(s.get("image"), "map") or _ph(2, "🗺"))
    btns = "".join(f'<a class="btn {"p" if i == 0 else "s"}" href="{E(_href(b.get("link")))}"{" target=_blank rel=noopener" if str(b.get("link", "")).startswith("http") else ""}>{E(b.get("text"))}</a>'
                   for i, b in enumerate((s.get("buttons") or [])[:3]) if b.get("text"))
    return (f'<section id="{E(s.get("id", "find-us"))}"><div class="wrap px-mapgrid"><div class="rv" data-anim="left">{m}</div>'
            f'<div class="rv" data-anim="right">{_head(s, center=False)}{"".join(f"<p>{E(p)}</p>" for p in (s.get("text") or [])[:4]) if isinstance(s.get("text"), list) else (f"<p>{E(s.get(chr(116)+chr(101)+chr(120)+chr(116)))}</p>" if s.get("text") else "")}'
            f'<div class="cta-row">{btns}</div></div></div></section>')


def sec_linkcols(s, ctx):
    cols = ""
    for c in (s.get("columns") or [])[:5]:
        links = "".join(f'<a href="{E(_href(l.get("link") or l.get("slug")))}">{E(l.get("title"))}</a>' for l in (c.get("links") or [])[:12])
        cols += f'<div><h4>{E(c.get("title"))}</h4>{links}</div>'
    return f'<section class="px-links"><div class="wrap px-lc">{cols}</div></section>' if cols else ""


RENDER = dict(slider_img=sec_slider_img, statcards=sec_statcards, promo=sec_promo, tiles=sec_tiles, catalog=sec_catalog,
              svcdetail=sec_svcdetail, banners=sec_banners, branches=sec_branches, logos=sec_logos, mapblock=sec_mapblock,
              linkcols=sec_linkcols)


# =========================================================================== header / menu / floating parts
def topbar(spec):
    t = spec.get("topbar") or {}
    if not t:
        return ""
    bits = []
    if t.get("phone"):
        bits.append(f'<a href="tel:{E(re.sub(r"[^+0-9]", "", t["phone"]))}">&#9742; {E(t["phone"])}</a>')
    if t.get("email"):
        bits.append(f'<a href="mailto:{E(t["email"])}">&#9993; {E(t["email"])}</a>')
    if t.get("text"):
        bits.append(f'<a href="{E(_href(t.get("link") or "#"))}">{E(t["text"])}</a>')
    wa = t.get("whatsapp") or spec.get("whatsapp")
    right = f'<a class="px-tbwa" target="_blank" rel="noopener" href="{E(wa_link(wa))}">Chat with us</a>' if wa else ""
    soc = "".join(f'<a href="{E(u)}" target="_blank" rel="noopener">{E(n)}</a>' for n, u in (t.get("social") or {}).items() if str(u).startswith("http"))
    return f'<div class="px-topbar"><div class="wrap"><div>{"".join(bits)}</div><div>{soc}{right}</div></div></div>'


def search_box(spec):
    if not spec.get("search"):
        return ""
    ph = spec.get("search") if isinstance(spec.get("search"), str) else "Search..."
    return (f'<div class="px-search" role="search"><input type="search" placeholder="{E(ph)}" aria-label="Search the website" autocomplete="off">'
            f'<div class="px-sres" hidden></div></div>')


def mega_item(m, href_fn):
    """menu item with "mega": [ {title, items:[{title, slug|link}]} ]"""
    cols = ""
    for g in (m.get("mega") or [])[:6]:
        links = "".join(f'<a href="{E(href_fn(x.get("slug") or x.get("link")))}">{E(x.get("title"))}</a>' for x in (g.get("items") or [])[:14])
        cols += f'<div class="px-mcol"><h4>{E(g.get("title"))}</h4>{links}</div>'
    return f'<div class="dd px-mega"><a href="{E(href_fn(m.get("slug") or "#"))}">{E(m.get("title"))}</a><div class="px-mpanel">{cols}</div></div>'


def floating(spec):
    f = spec.get("float") or {}
    out = ""
    if f.get("location"):
        out += f'<a class="px-fl loc" href="{E(_href(f["location"]))}" aria-label="Our locations">&#128205;</a>'
    if f.get("phone"):
        out += f'<a class="px-fl call" href="tel:{E(re.sub(r"[^+0-9]", "", f["phone"]))}" aria-label="Call us">&#9742;</a>'
    return (f'<div class="px-flbox">{out}</div>' if out else "") + '<button class="px-top" aria-label="Back to top">&#8593;</button><div class="px-prog"></div>'


# =========================================================================== build helpers
def expand(spec):
    """Before building: catalogue items -> their own detail pages (hidden from the menu); 'mega':'auto' menus."""
    pages = spec.get("pages") or []
    pages[:] = [p for p in pages if not p.get("_gen")]
    items, cat_title, cat_page = [], "Services", "index"
    for p in pages:
        for s in p.get("sections") or []:
            if s.get("type") == "catalog":
                cat_title = s.get("title") or cat_title
                cat_page = p.get("slug") or "index"
                for it in s.get("items") or []:
                    it["slug"] = it.get("slug") or slug(it.get("title"))
                    if not any(x["slug"] == it["slug"] for x in items):
                        items.append(it)
    quote = next((p.get("slug") for p in pages if p.get("slug") == "quote"), "")
    for it in items:
        rel = [x for x in items if x is not it and x.get("category") == it.get("category")][:4] or [x for x in items if x is not it][:4]
        sec = [{"type": "pagehead", "crumb": f"{cat_title} / {it.get('category') or ''}".strip(" /"), "title": it.get("title", ""),
                "subtitle": it.get("short", "")},
               {"type": "svcdetail", "item": it}]
        if rel:
            sec.append({"type": "catalog", "title": "You may also like", "items": rel, "filter": False, "alt": True})
        pages.append({"slug": "service-" + it["slug"], "title": it.get("title", ""), "hidden": True, "_gen": True,
                      "description": str(it.get("short") or "")[:155], "sections": sec})
    # mega menu "auto": columns from the catalogue categories
    for m in spec.get("menu") or []:
        if m.get("mega") == "auto" and items:
            groups = {}
            for it in items:
                groups.setdefault(it.get("category") or cat_title, []).append({"title": it.get("title"), "slug": "service-" + it["slug"]})
            m["mega_built"] = [{"title": k, "items": v} for k, v in groups.items()]
            m.setdefault("slug", cat_page)
    spec["_quote_page"] = (quote + ".html") if quote else ""
    return spec


def search_index(spec, written):
    idx = []
    for p in spec.get("pages") or []:
        name = "index.html" if p.get("slug") == "index" else f"{p.get('slug')}.html"
        if name not in written:
            continue
        txt = []
        for s in p.get("sections") or []:
            for k in ("title", "subtitle"):
                if s.get(k):
                    txt.append(str(s[k]))
        idx.append({"t": p.get("title") or spec.get("brand"), "u": name, "d": (p.get("description") or " ".join(txt))[:160],
                    "c": "Service" if p.get("_gen") else "Page"})
    return idx


def sanitize(spec, brief):
    """Numbers / addresses / phones / prices only if the user gave them."""
    b = re.sub(r"\s+", " ", (brief or "")).lower()
    has = lambda v: bool(str(v or "").strip()) and re.sub(r"\s+", " ", str(v)).strip().lower() in b
    nums = set(re.findall(r"\d+", b))
    num_ok = lambda v: all(d in nums for d in re.findall(r"\d+", str(v or "")))
    for p in spec.get("pages") or []:
        keep = []
        for s in p.get("sections") or []:
            t = s.get("type")
            if t == "statcards":
                s["items"] = [i for i in (s.get("items") or []) if num_ok(i.get("value")) and num_ok(i.get("text"))]
                if not s["items"]:
                    continue
            elif t == "branches":
                items = []
                for br in s.get("items") or []:
                    for k in ("address", "phone", "hours", "lat", "lng"):
                        if br.get(k) and not has(br[k]):
                            br.pop(k)
                    if has(br.get("name")) or br.get("address"):
                        items.append(br)
                s["items"] = items
                if not items:
                    continue
            elif t == "catalog":
                for it in s.get("items") or []:
                    if it.get("price") and not has(it["price"]):
                        it.pop("price")
            elif t == "logos":
                s["items"] = [x for x in (s.get("items") or []) if has(x.get("title") if isinstance(x, dict) else x)]
                if not s["items"]:
                    continue
            keep.append(s)
        p["sections"] = keep
    tb = spec.get("topbar") or {}
    for k in ("phone", "email", "whatsapp"):
        if tb.get(k) and not has(tb[k]) and re.sub(r"[^0-9]", "", str(tb[k])) not in re.sub(r"[^0-9]", "", b):
            tb.pop(k)
    fl = spec.get("float") or {}
    if fl.get("phone") and re.sub(r"[^0-9]", "", str(fl["phone"])) not in re.sub(r"[^0-9]", "", b):
        fl.pop("phone")
    return spec


def make_images(folder, spec, limit=14, say=None):
    """Optional: pictures for slider / tiles / catalogue items with the local picture model."""
    try:
        from tools import image_gen as G
        if not G.local_ready():
            return "Pictures skipped: local picture model not installed (Install_ImageAI.bat)."
    except Exception as e:
        return f"Pictures skipped: {e}"
    from PIL import Image
    topic = spec.get("description") or spec.get("tagline") or spec.get("brand")
    jobs = []
    for p in spec.get("pages") or []:
        if p.get("_gen"):
            continue
        for s in p.get("sections") or []:
            t = s.get("type")
            if t == "slider_img":
                for sl in s.get("slides") or []:
                    jobs.append((sl, "image", f"wide professional advertising photo for {topic}: {sl.get('title') or ''}. no text", "wide", (1600, 640)))
            elif t in ("tiles", "catalog", "banners"):
                for it in s.get("items") or []:
                    jobs.append((it, "image", f"professional product / service photo: {it.get('title')} ({topic}). clean background, no text",
                                 "square", (900, 900) if t != "banners" else (1200, 600)))
    os.makedirs(os.path.join(folder, "assets"), exist_ok=True)
    n = 0
    for obj, key, prompt, size, wh in jobs:
        if n >= limit:
            break
        if str(obj.get(key) or "").startswith("assets/"):
            continue
        name = f"assets/px-{slug(obj.get('title') or obj.get('label') or n)}-{n}.jpg"
        tmp = os.path.join(folder, name + ".png")
        try:
            if say:
                say(f"🎨 picture {n + 1}: {obj.get('title') or ''}")
            w, h, _ = G.SIZES.get(size, G.SIZES["wide"])
            G._local_batch(G._enrich(prompt), w, h, [tmp], [int(time.time()) % 99999 + n])
            Image.open(tmp).convert("RGB").resize(wh).save(os.path.join(folder, name), quality=82, optimize=True)
            os.remove(tmp)
            obj[key] = name
            n += 1
        except Exception as e:
            return f"Pictures stopped after {n}: {e}"
    return f"{n} AI pictures made (marked AI-generated: replace with real photos of the business when you have them)."


# =========================================================================== AI instructions for this style
SCHEMA = """PRO SECTION TYPES (big-company style, use for shops, service companies, branches, catalogues):
  {"type":"slider_img","slides":[{"title":"short","subtitle":"","cta":"Order now","link":"services","image":""}]}   (full-width picture slider; pictures added later)
  {"type":"statcards","items":[{"icon":"emoji","value":"ONLY a number the user gave e.g. 39+","label":"Years","text":"since 1987"}]}
  {"type":"promo","icon":"emoji","label":"Offer","title":"","text":"","cta":"Claim now","link":"contact"}
  {"type":"tiles","title":"A one-stop shop for all your needs","highlight":"all your needs","items":[{"title":"","text":"","icon":"emoji","link":"services"}]}
  {"type":"catalog","title":"Our services","highlight":"services","items":[{"title":"Business cards","category":"Printing","icon":"emoji","short":"one line",
       "description":["paragraph"],"features":["",""],"options":[{"name":"Paper","value":"..."}],"faq":[{"q":"","a":""}]}]}
       -> every item automatically gets its own detail page with gallery, order buttons and related items
  {"type":"banners","items":[{"title":"","text":"","cta":"","link":""}]}   {"type":"logos","title":"Our clients","items":["ONLY names the user gave"]}
  {"type":"branches","title":"Our locations","items":[{"name":"","city":"","address":"ONLY if given","phone":"ONLY if given","hours":""}]}
  {"type":"mapblock","title":"","text":"","address":"ONLY if given","buttons":[{"text":"Find us","link":"locations"}]}
  {"type":"linkcols","columns":[{"title":"Services","links":[{"title":"","link":"services"}]}]}
Header options: "topbar":{"phone":"ONLY if given","text":"24/7 support","whatsapp":"ONLY if given"}, "search":"Search 500+ products" or true,
"menu":[{"title":"Home","slug":"index"},{"title":"Services","mega":"auto"}, ...] ("mega":"auto" = mega menu built from the catalog categories),
"float":{"location":"locations","phone":"ONLY if given"}"""

GUIDE = ("STRUCTURE FOR A PROFESSIONAL BIG-COMPANY / SERVICES WEBSITE (multi-page, like large retail or service brands): "
         "Home = slider_img (3 slides with short offers) + statcards (only real numbers) + promo + tiles (4 main categories, title with highlight) + "
         "catalog (8-12 best services, limit 8, all_link to the services page) + banners (2) + mapblock or branches + cta + contact. "
         "Pages: services (pagehead + catalog with ALL items in categories, 3-6 items per category, each with description, features, options, faq), "
         "about (pagehead + about + statcards + logos), locations (pagehead + branches) if the user gave addresses, contact (pagehead + contact). "
         "Set topbar, search, a menu with 'mega':'auto' for Services, float. Use the brand colours the user asked for (style). Write SPECIFIC, "
         "useful text for every service (what it is, who it is for, why choose us) - no filler.")


# =========================================================================== CSS + JS
CSS = r"""
/* ---------- WEB PRO KIT ---------- */
.menu a,.menu .btn{white-space:nowrap}.px-search~.menu{gap:20px}.dd>a{white-space:nowrap}
.pagehead .crumb{color:#fff;opacity:.75}.px-main .px-ph{aspect-ratio:4/3}.px-main:has(.px-ph){aspect-ratio:auto}
.px-topbar{background:var(--navy,#0b2545);color:#fff;font-size:.85rem}.px-topbar .wrap{display:flex;justify-content:space-between;gap:14px;height:38px;align-items:center;overflow:hidden}
.px-topbar a{color:#e7edf7;margin-inline-end:18px;white-space:nowrap}.px-topbar a:hover{color:#fff;text-decoration:none}.px-tbwa{background:#25d366;color:#fff!important;padding:5px 12px;border-radius:999px;font-weight:600;margin:0!important}
header.nav{transition:box-shadow .3s,height .3s}header.nav.small{box-shadow:0 8px 30px -12px rgba(0,0,0,.35)}header.nav.small .wrap{height:58px}
.px-search{position:relative;flex:0 1 340px;margin:0 18px}.px-search input{padding:9px 16px 9px 38px;border-radius:999px;font-size:.92rem;background:var(--bg2)}
.px-search:before{content:"\2315";position:absolute;inset-inline-start:14px;top:50%;transform:translateY(-52%);color:var(--muted);font-size:1.05rem}
.px-sres{position:absolute;top:calc(100% + 6px);inset-inline:0;background:var(--card);border:1px solid var(--border);border-radius:var(--r);box-shadow:0 24px 60px -20px rgba(0,0,0,.4);max-height:60vh;overflow:auto;z-index:80;padding:6px}
.px-sres a{display:block;padding:10px 12px;border-radius:8px;color:var(--fg)}.px-sres a:hover,.px-sres a.on{background:var(--bg2);text-decoration:none}.px-sres small{display:block;color:var(--muted)}
.px-mega{position:static!important}.px-mega>.px-mpanel{display:none;position:absolute;inset-inline:0;top:100%;background:var(--card);border-top:1px solid var(--border);box-shadow:0 30px 60px -30px rgba(0,0,0,.4);padding:28px max(24px,calc((100vw - var(--max))/2));grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:22px;animation:px-drop .25s ease}
.px-mega:hover>.px-mpanel,.px-mega:focus-within>.px-mpanel{display:grid}.px-mcol h4{margin:0 0 8px;font:700 .82rem var(--head);text-transform:uppercase;letter-spacing:.08em;color:var(--accent)}
.px-mcol a{display:block;padding:5px 0;color:var(--fg);font-size:.93rem}.px-mcol a:hover{color:var(--accent);text-decoration:none;transform:translateX(3px)}
@keyframes px-drop{from{opacity:0;transform:translateY(-8px)}to{opacity:1;transform:none}}
.px-slider{position:relative;padding:0;overflow:hidden;aspect-ratio:21/8;max-height:78vh;min-height:300px;background:var(--bg2)}.px-slider.tall{aspect-ratio:16/8}
.px-slide{position:absolute;inset:0;opacity:0;visibility:hidden;transition:opacity 1s ease,visibility 1s}.px-slide.on{opacity:1;visibility:visible;z-index:1}
.px-slide img,.px-slide .px-grad{width:100%;height:100%;object-fit:cover}.px-slide .kb{transform:scale(1.08);transition:transform 7s ease-out}.px-slide.on .kb{transform:scale(1)}
.px-cap{position:absolute;inset:0;display:flex;align-items:center;background:linear-gradient(90deg,rgba(5,12,28,.78),rgba(5,12,28,.15) 70%);color:#fff}
.px-cap.dark{background:none;color:var(--fg)}.px-cap h2{color:inherit;font-size:clamp(1.8rem,4.6vw,3.6rem);max-width:700px;margin-bottom:.3em}.px-cap p{color:inherit;opacity:.9;font-size:1.15rem;max-width:560px}
.px-slide.on .px-cap .wrap>*{animation:px-up .9s both}.px-slide.on .px-cap .wrap>*:nth-child(2){animation-delay:.15s}.px-slide.on .px-cap .wrap>*:nth-child(3){animation-delay:.3s}.px-slide.on .px-cap .wrap>*:nth-child(4){animation-delay:.45s}
@keyframes px-up{from{opacity:0;transform:translateY(24px)}to{opacity:1;transform:none}}
.px-slink{position:absolute;inset:0;z-index:2}.px-arr{position:absolute;z-index:3;top:50%;transform:translateY(-50%);width:46px;height:46px;border-radius:50%;border:0;background:rgba(255,255,255,.85);color:#111;font-size:1.1rem;cursor:pointer;box-shadow:0 8px 20px rgba(0,0,0,.25);transition:transform .2s}
.px-arr:hover{transform:translateY(-50%) scale(1.1)}.px-arr.prev{inset-inline-start:18px}.px-arr.next{inset-inline-end:18px}
.px-dots{position:absolute;z-index:3;bottom:16px;inset-inline:0;display:flex;justify-content:center;gap:8px}.px-dots button{width:10px;height:10px;border-radius:999px;border:0;background:rgba(255,255,255,.6);cursor:pointer;transition:width .3s}.px-dots button.on{width:30px;background:var(--accent)}
section.px-tight{padding:42px 0}
.px-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:20px}.px-stat{background:var(--card);border:1px solid var(--border);border-radius:var(--r);padding:26px 18px;text-align:center;box-shadow:0 14px 40px -28px rgba(0,0,0,.4);transition:transform .25s}
.px-stat:hover{transform:translateY(-6px)}.px-stat b{display:block;font:800 1.9rem var(--head);color:var(--accent);margin-top:8px}.px-stat span{font-weight:600;color:var(--fg)}.px-stat small{display:block;color:var(--muted)}
.px-ico{width:58px;height:58px;margin:0 auto;border-radius:50%;display:grid;place-items:center;font-size:1.6rem;background:color-mix(in srgb,var(--accent) 12%,transparent)}
.px-promo{display:flex;align-items:center;gap:20px;padding:20px 26px;border-radius:var(--r);background:linear-gradient(90deg,color-mix(in srgb,var(--accent) 10%,var(--card)),var(--card));border:1px solid var(--border)}
.px-promo .px-ico{margin:0;flex:none}.px-pt{flex:1}.px-pt h3{margin:0}.px-pt p{margin:4px 0 0}.px-lab{font-size:.75rem;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:var(--accent)}
.px-h .hl{color:var(--accent);position:relative;white-space:nowrap}.px-h .hl:after{content:"";position:absolute;inset-inline:0;bottom:-8px;height:4px;border-radius:4px;background:var(--accent);transform:scaleX(0);transform-origin:left;transition:transform .9s .3s}.rv.in .px-h .hl:after,.head.in .hl:after{transform:scaleX(1)}
.head.left{text-align:start;margin-inline:0}
.px-tiles{display:grid;gap:18px}.px-tiles.c4{grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}.px-tiles.c3{grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}.px-tiles.c2{grid-template-columns:repeat(auto-fit,minmax(340px,1fr))}
.px-tile{position:relative;display:block;aspect-ratio:4/5;border-radius:var(--r);overflow:hidden;color:#fff;isolation:isolate}.px-tile img,.px-tile .px-ph{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;transition:transform .7s ease}
.px-tile:hover img,.px-tile:hover .px-ph{transform:scale(1.08)}.px-tile:after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,transparent 40%,rgba(0,0,0,.78));z-index:0}
.px-tc{position:absolute;inset-inline:0;bottom:0;padding:20px;z-index:1}.px-tc h3{color:#fff;margin:0}.px-tc p{color:#e8e8e8;margin:4px 0 0;font-size:.92rem}.px-tile:hover{text-decoration:none}
.px-go{position:absolute;inset-inline-end:18px;bottom:20px;width:36px;height:36px;border-radius:50%;background:var(--accent);display:grid;place-items:center;transform:translateX(-8px);opacity:0;transition:.3s}.px-tile:hover .px-go{transform:none;opacity:1}
.px-ph{display:grid;place-items:center;width:100%;height:100%}.px-ph span{font-size:3rem;filter:drop-shadow(0 6px 14px rgba(0,0,0,.25))}
.px-chips{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;margin:-20px 0 30px}.px-chips button{padding:9px 18px;border-radius:999px;border:1px solid var(--border);background:var(--card);color:var(--fg);font:600 .92rem var(--body);cursor:pointer;transition:.2s}
.px-chips button.on,.px-chips button:hover{background:var(--accent);border-color:var(--accent);color:var(--onacc)}
.px-cards{display:grid;gap:22px;grid-template-columns:repeat(auto-fill,minmax(240px,1fr))}.px-card{display:flex;flex-direction:column;background:var(--card);border:1px solid var(--border);border-radius:var(--r);overflow:hidden;color:var(--fg);transition:transform .3s,box-shadow .3s}
.px-card:hover{transform:translateY(-8px);box-shadow:0 26px 50px -26px rgba(0,0,0,.45);text-decoration:none}.px-pic{aspect-ratio:1/1;overflow:hidden;background:var(--bg2)}.px-pic img,.px-pic .px-ph{width:100%;height:100%;object-fit:cover;transition:transform .6s}.px-card:hover .px-pic img,.px-card:hover .px-ph{transform:scale(1.07)}
.px-cb{padding:18px;display:flex;flex-direction:column;gap:6px;flex:1}.px-cb h3{margin:0;font-size:1.08rem}.px-cb p{margin:0;font-size:.93rem}.px-cat{font-size:.72rem;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:var(--accent)}
.px-cf{margin-top:auto;display:flex;justify-content:space-between;align-items:center;padding-top:8px}.px-more{color:var(--accent);font-weight:600;font-size:.9rem}.px-price,.px-bigprice{font-weight:800;color:var(--fg)}.px-bigprice{font-size:1.6rem}
.px-center{text-align:center;margin-top:34px}
.px-svc{padding-top:54px}.px-svcgrid{display:grid;grid-template-columns:1.05fr .95fr;gap:46px;align-items:start}.px-gal{position:sticky;top:96px}.px-main{border-radius:var(--r);overflow:hidden;aspect-ratio:1/1;background:var(--bg2);border:1px solid var(--border)}
.px-main img{width:100%;height:100%;object-fit:cover;transition:opacity .3s}.px-thumbs{display:flex;gap:10px;margin-top:12px;flex-wrap:wrap}.px-th{width:72px;height:72px;padding:0;border-radius:10px;overflow:hidden;border:2px solid transparent;cursor:pointer;background:none}.px-th.on{border-color:var(--accent)}.px-th img{width:100%;height:100%;object-fit:cover}
.px-info h1{font-size:clamp(1.8rem,4vw,2.8rem)}.px-opts{width:100%;border-collapse:collapse;margin-top:24px}.px-opts th,.px-opts td{padding:11px 14px;border-bottom:1px solid var(--border);text-align:start}.px-opts th{color:var(--muted);font-weight:600;width:38%}
.px-desc{max-width:820px;margin:50px auto 0}.px-desc p{font-size:1.05rem;color:var(--fg)}.px-faq{max-width:820px;margin:40px auto 0}
.px-banners{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px}.px-banner{position:relative;display:block;border-radius:var(--r);overflow:hidden;aspect-ratio:2/1;color:#fff}.px-banner img,.px-banner .px-ph{width:100%;height:100%;object-fit:cover;transition:transform .7s}
.px-banner:hover img,.px-banner:hover .px-ph{transform:scale(1.06)}.px-bc{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:center;padding:30px;background:linear-gradient(90deg,rgba(0,0,0,.6),transparent)}.px-bc h3{color:#fff;font-size:1.5rem;margin:0}.px-bc p{color:#eee}.px-bc .btn{align-self:flex-start;background:#fff;color:#111;padding:10px 18px}
.px-branches{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px}.px-branch{background:var(--card);border:1px solid var(--border);border-radius:var(--r);padding:22px;transition:transform .25s}.px-branch:hover{transform:translateY(-5px)}
.px-branch h3{margin:0 0 8px}.px-branch p{margin:0 0 6px;color:var(--fg);font-size:.93rem}.px-bb{display:flex;gap:8px;margin-top:12px}.px-bb .btn{padding:8px 14px;font-size:.88rem}.px-branch small.dist{color:var(--accent);font-weight:700}
.px-marquee{overflow:hidden;mask-image:linear-gradient(90deg,transparent,#000 10%,#000 90%,transparent)}.px-track{display:flex;gap:56px;width:max-content;animation:px-mq 40s linear infinite;padding:10px 0}.px-marquee:hover .px-track{animation-play-state:paused}
.px-logo img{height:48px;width:auto;filter:grayscale(1);opacity:.75;transition:.3s}.px-logo img:hover{filter:none;opacity:1}.px-logo.t{font:700 1.3rem var(--head);color:var(--muted);white-space:nowrap}@keyframes px-mq{to{transform:translateX(-50%)}}
.px-mapgrid{display:grid;grid-template-columns:1.2fr .8fr;gap:44px;align-items:center}.px-map{width:100%;aspect-ratio:16/10;border:0;border-radius:var(--r)}
.px-links{padding:56px 0 30px;background:var(--bg2);border-top:1px solid var(--border)}.px-lc{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:26px}.px-lc h4{margin:0 0 10px;font:700 1rem var(--head)}.px-lc a{display:block;color:var(--muted);padding:3px 0}.px-lc a:hover{color:var(--accent)}
.px-flbox{position:fixed;bottom:92px;inset-inline-end:23px;z-index:60;display:flex;flex-direction:column;gap:10px}.px-fl{width:48px;height:48px;border-radius:50%;display:grid;place-items:center;color:#fff;font-size:1.25rem;box-shadow:0 10px 24px -8px rgba(0,0,0,.5);transition:transform .2s}
.px-fl:hover{transform:scale(1.1);text-decoration:none}.px-fl.loc{background:#e5484d}.px-fl.call{background:var(--accent)}
.px-top{position:fixed;bottom:18px;inset-inline-start:18px;z-index:60;width:44px;height:44px;border-radius:50%;border:1px solid var(--border);background:var(--card);color:var(--fg);cursor:pointer;opacity:0;transform:translateY(20px);transition:.3s;pointer-events:none}
.px-top.show{opacity:1;transform:none;pointer-events:auto}.px-prog{position:fixed;top:0;inset-inline-start:0;height:3px;width:0;background:linear-gradient(90deg,var(--accent),var(--accent2));z-index:99}
.rv[data-anim=zoom]{transform:scale(.94)}.rv[data-anim=left]{transform:translateX(-40px)}.rv[data-anim=right]{transform:translateX(40px)}.rv.in[data-anim]{transform:none}
img[loading=lazy]{opacity:0;transition:opacity .6s}img[loading=lazy].ld{opacity:1}
@media(max-width:960px){.px-search{display:none}.px-svcgrid,.px-mapgrid{grid-template-columns:1fr}.px-gal{position:static}.px-mega>.px-mpanel{position:static;display:none;padding:10px 0 0 14px;box-shadow:none;border:0;background:none;grid-template-columns:1fr}.px-mega.open>.px-mpanel{display:grid}.px-mega:hover>.px-mpanel{display:none}.px-mega.open:hover>.px-mpanel{display:grid}}
@media(max-width:700px){.px-slider{aspect-ratio:4/5;max-height:none}.px-topbar .wrap>div:first-child a:nth-child(n+2){display:none}.px-promo{flex-direction:column;text-align:center}.px-arr{display:none}}
@media(prefers-reduced-motion:reduce){.px-track{animation:none}.px-slide .kb{transform:none}}
"""

JS = r"""
(function(){var d=document,w=window;
/* stagger: cards in a group appear one after another */
d.querySelectorAll('.stagger').forEach(function(g){[].forEach.call(g.children,function(c,i){c.style.transitionDelay=Math.min(i*70,560)+'ms'})});
/* lazy pictures fade in */
d.querySelectorAll('img[loading=lazy]').forEach(function(im){if(im.complete)im.classList.add('ld');else im.addEventListener('load',function(){im.classList.add('ld')})});
/* header shrink, progress bar, back to top */
var hd=d.querySelector('header.nav'),pg=d.querySelector('.px-prog'),tp=d.querySelector('.px-top');
function sc(){var y=w.scrollY,h=d.documentElement.scrollHeight-innerHeight;hd&&hd.classList.toggle('small',y>40);if(pg)pg.style.width=(h>0?y/h*100:0)+'%';tp&&tp.classList.toggle('show',y>600)}
w.addEventListener('scroll',sc,{passive:true});sc();tp&&tp.addEventListener('click',function(){w.scrollTo({top:0,behavior:'smooth'})});
/* picture slider: autoplay, arrows, dots, swipe, pause on hover / hidden tab */
d.querySelectorAll('.px-slider').forEach(function(sl){var s=sl.querySelectorAll('.px-slide'),dt=sl.querySelectorAll('.px-dots button'),i=0,tm;if(s.length<2)return;
function go(n){s[i].classList.remove('on');dt[i]&&dt[i].classList.remove('on');i=(n+s.length)%s.length;s[i].classList.add('on');dt[i]&&dt[i].classList.add('on')}
function play(){clearInterval(tm);if(!matchMedia('(prefers-reduced-motion: reduce)').matches)tm=setInterval(function(){if(!d.hidden)go(i+1)},5500)}
dt.forEach(function(b,k){b.onclick=function(){go(k);play()}});var p=sl.querySelector('.prev'),n=sl.querySelector('.next');p&&(p.onclick=function(){go(i-1);play()});n&&(n.onclick=function(){go(i+1);play()});
var x0=null;sl.addEventListener('touchstart',function(e){x0=e.touches[0].clientX},{passive:true});sl.addEventListener('touchend',function(e){if(x0===null)return;var dx=e.changedTouches[0].clientX-x0;if(Math.abs(dx)>45){go(i+(dx<0?1:-1));play()}x0=null});
sl.addEventListener('mouseenter',function(){clearInterval(tm)});sl.addEventListener('mouseleave',play);play()});
/* filter chips (catalogue / branches) */
d.querySelectorAll('.px-chips').forEach(function(ch){var box=ch.parentNode.querySelector('.px-cards,.px-branches');ch.addEventListener('click',function(e){var b=e.target.closest('button[data-f]');if(!b||!box)return;
[].forEach.call(ch.querySelectorAll('button'),function(x){x.classList.toggle('on',x===b)});var f=b.getAttribute('data-f');[].forEach.call(box.children,function(c){c.style.display=!f||c.getAttribute('data-cat')===f?'':'none'})})});
/* near me: sort branches by distance */
d.querySelectorAll('.px-near').forEach(function(b){b.onclick=function(){var box=b.closest('.wrap').querySelector('.px-branches');if(!navigator.geolocation||!box)return;b.textContent='Locating...';
navigator.geolocation.getCurrentPosition(function(p){var la=p.coords.latitude,lo=p.coords.longitude,R=6371,rad=Math.PI/180;var cards=[].slice.call(box.children).map(function(c){var a=parseFloat(c.dataset.lat),o=parseFloat(c.dataset.lng),dd=1e9;
if(!isNaN(a)){var x=Math.sin((a-la)*rad/2),y=Math.sin((o-lo)*rad/2);dd=2*R*Math.asin(Math.sqrt(x*x+Math.cos(la*rad)*Math.cos(a*rad)*y*y));var s=c.querySelector('small.dist')||c.insertBefore(d.createElement('small'),c.firstChild.nextSibling);s.className='dist';s.textContent=dd.toFixed(1)+' km away'}
return[dd,c]});cards.sort(function(a,b){return a[0]-b[0]}).forEach(function(x){x[1].style.display='';box.appendChild(x[1])});b.innerHTML='&#128205; Nearest first'},function(){b.textContent='Location not allowed'})}});
/* service gallery */
d.querySelectorAll('.px-gal').forEach(function(g){var m=g.querySelector('.px-main img');g.querySelectorAll('.px-th').forEach(function(t){t.onclick=function(){if(!m)return;m.style.opacity=0;setTimeout(function(){m.src=t.dataset.src;m.style.opacity=1},180);g.querySelectorAll('.px-th').forEach(function(x){x.classList.toggle('on',x===t)})}})});
/* mega menu on phones: tap to open */
d.querySelectorAll('.px-mega>a').forEach(function(a){a.addEventListener('click',function(e){if(innerWidth<=960){e.preventDefault();a.parentNode.classList.toggle('open')}})});
/* live search */
var sb=d.querySelector('.px-search');if(sb){var inp=sb.querySelector('input'),res=sb.querySelector('.px-sres'),idx=null,sel=-1;
function load(){if(idx)return Promise.resolve(idx);return fetch('search.json').then(function(r){return r.json()}).then(function(j){idx=j;return j}).catch(function(){idx=[];return idx})}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function show(){var q=inp.value.trim().toLowerCase();if(!q){res.hidden=true;return}load().then(function(ix){var ws=q.split(/\s+/);var hits=ix.map(function(x){var t=(x.t+' '+x.d).toLowerCase(),s=0;ws.forEach(function(wd){if(x.t.toLowerCase().indexOf(wd)>=0)s+=3;else if(t.indexOf(wd)>=0)s+=1;else s-=5});return[s,x]}).filter(function(h){return h[0]>0}).sort(function(a,b){return b[0]-a[0]}).slice(0,8);
sel=-1;res.innerHTML=hits.length?hits.map(function(h){return'<a href="'+esc(h[1].u)+'"><b>'+esc(h[1].t)+'</b><small>'+esc(h[1].c+' · '+h[1].d.slice(0,80))+'</small></a>'}).join(''):'<div style="padding:10px;color:var(--muted)">No results</div>';res.hidden=false})}
inp.addEventListener('focus',load);inp.addEventListener('input',show);inp.addEventListener('keydown',function(e){var a=res.querySelectorAll('a');if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();sel=Math.max(0,Math.min(a.length-1,sel+(e.key==='ArrowDown'?1:-1)));a.forEach(function(x,k){x.classList.toggle('on',k===sel)})}else if(e.key==='Enter'&&a.length){location.href=(a[sel]||a[0]).getAttribute('href')}else if(e.key==='Escape'){res.hidden=true}});
d.addEventListener('click',function(e){if(!sb.contains(e.target))res.hidden=true})}
})();
"""
