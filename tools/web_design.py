"""
WEBSITE DESIGN FIRST - make the LOOK for your customer before any real content.

Step 1  make_website_design : builds 3 different DESIGN PREVIEWS (A / B / C) of the website with neutral sample text, in seconds, no AI model
                              needed. Each page carries a small "DESIGN PREVIEW - sample content" label. A page  choose.html  shows the
                              three side by side so the customer can pick (or send the zip to the customer).
Step 2  choose_design       : when the customer says "B is nice", this turns B into the real, editable site (label removed).
Step 3  open_site_editor    : (tools/site_editor.py) edit every text/picture/colour with forms + live preview, and press the AI buttons
                              to fill or improve the words from the real business facts.

The sample text only shows how the design looks (headline lengths, cards, buttons). It contains no invented facts: no real numbers,
awards, names or contacts - those come later from you / the customer.
"""
import json
import os
import re
import shutil
import time

try:
    from tools.registry import tool
except Exception:
    def tool(*a, **k):
        return lambda f: f

from tools import web_studio as W

KINDS = {
    "contractor": r"contract|construction|engineering|real estate|developer|build|infrastructure|mep|fit-?out",
    "restaurant": r"restaurant|cafe|coffee|bakery|food|catering|menu|kitchen",
    "clinic": r"clinic|doctor|dental|dentist|medical|health|hospital|pharmacy|wellness|spa",
    "shop": r"shop|store|retail|fashion|boutique|e-?commerce|products?|jewel",
    "tech": r"software|\bit\b|tech|digital|agency|startup|saas|app|ai\b|cyber|cloud|marketing",
    "education": r"school|academy|course|training|institute|university|tutor|learn",
}
STYLE_FOR = {"contractor": ["construction", "corporate", "modern-dark"], "restaurant": ["luxury", "playful", "nature"],
             "clinic": ["clean-light", "nature", "corporate"], "shop": ["playful", "luxury", "clean-light"],
             "tech": ["modern-dark", "clean-light", "corporate"], "education": ["playful", "corporate", "clean-light"],
             "generic": ["modern-dark", "clean-light", "luxury"]}


def kind_of(text):
    t = (text or "").lower()
    for k, rx in KINDS.items():
        if re.search(rx, t):
            return k
    return "generic"


# ------------------------------------------------------------------ sample content
def _faq():
    return {"type": "faq", "title": "Frequently asked questions", "items": [
        {"q": "How do I get started?", "a": "Send us a short message and we will reply with the next steps."},
        {"q": "How long does it usually take?", "a": "Sample answer: timing depends on the size of the work."},
        {"q": "Can I see examples first?", "a": "Sample answer: yes, ask us and we will share relevant examples."}]}


def sample_sections(kind, brand, variant):
    cta = {"type": "cta", "title": "Ready to start?", "subtitle": "Tell us about your needs and we will get back to you.", "cta": "Contact us", "cta_link": "#contact"}
    contact = {"type": "contact", "title": "Get in touch", "subtitle": "We would love to hear from you."}
    hero_variants = [
        {"type": "hero", "layout": "split", "eyebrow": "Welcome", "title": f"{brand}: a clear headline goes here", "subtitle": "One or two sentences that explain what you do and who it is for.", "cta": "Get started", "cta2": "Learn more", "cta2_link": "#features"},
        {"type": "hero", "layout": "center", "eyebrow": "Welcome", "title": "A bold headline that fits on two lines", "subtitle": "One or two sentences that explain what you do and who it is for.", "cta": "Get started", "cta2": "Learn more", "cta2_link": "#features"},
        {"type": "hero_slider", "slides": [{"eyebrow": "Welcome", "title": "First short tagline", "subtitle": "A supporting sentence for the first slide.", "cta": "Get started"},
                                           {"title": "Second short tagline", "subtitle": "A supporting sentence for the second slide."},
                                           {"title": "Third short tagline", "subtitle": "A supporting sentence for the third slide."}]},
    ]
    hero = hero_variants[variant % 3]
    feats = {
        "contractor": ("Our services", [("🏗️", "Building construction"), ("🛣️", "Infrastructure"), ("🏠", "Residential projects"), ("🏢", "Commercial projects"), ("🔧", "Fit-out and MEP"), ("📐", "Project management")]),
        "restaurant": ("What we serve", [("🍽️", "Signature dishes"), ("☕", "Fresh drinks"), ("🥗", "Healthy options"), ("🎉", "Events and catering")]),
        "clinic": ("Our care", [("🩺", "General checkups"), ("🦷", "Specialist treatment"), ("💊", "Prevention"), ("👨‍⚕️", "Friendly team")]),
        "shop": ("Why shop with us", [("✨", "Quality products"), ("🚚", "Fast delivery"), ("↩️", "Easy returns"), ("💬", "Helpful support")]),
        "tech": ("What we do", [("💻", "Software"), ("☁️", "Cloud and hosting"), ("🔒", "Security"), ("📈", "Growth")]),
        "education": ("What you can learn", [("📚", "Clear lessons"), ("🧑‍🏫", "Expert teachers"), ("🏆", "Practical projects"), ("🕒", "Flexible time")]),
        "generic": ("What we offer", [("⭐", "Service one"), ("🚀", "Service two"), ("🤝", "Service three")]),
    }[kind]
    features = {"type": "features", "title": feats[0], "subtitle": "A short line that introduces this section.",
                "items": [{"icon": i, "title": t, "text": "One short sentence that explains this item in simple words."} for i, t in feats[1]]}
    about = {"type": "about", "eyebrow": "About us", "title": "A short story about your company",
             "text": ["Two or three sentences that describe who you are and what you stand for. This is sample text that will be replaced."],
             "bullets": ["First point worth remembering", "Second point worth remembering", "Third point worth remembering"]}
    steps = {"type": "steps", "title": "How it works", "items": [{"title": "Tell us", "text": "Share what you need."}, {"title": "We plan", "text": "We prepare a clear proposal."}, {"title": "We deliver", "text": "We do the work and check it with you."}]}
    gallery = {"type": "gallery", "title": "Gallery", "items": [{"title": "Image one"}, {"title": "Image two"}, {"title": "Image three"}, {"title": "Image four"}, {"title": "Image five"}, {"title": "Image six"}]}
    projects = {"type": "projects", "eyebrow": "Portfolio", "title": "Featured projects", "more": "View all projects",
                "items": [{"title": f"Project name {n}", "client": "Client name", "value": "Value", "location": "Location", "status": st}
                          for n, st in ((1, "Completed"), (2, "Ongoing"), (3, "Completed"))]}
    certs = {"type": "certs", "title": "Certifications and standards", "items": [{"icon": "🏅", "title": "Certificate name", "text": "Short description"}, {"icon": "✅", "title": "Standard name", "text": "Short description"}]}
    clients = {"type": "clients", "title": "Trusted by", "items": ["Client one", "Client two", "Client three", "Client four"]}
    offices = {"type": "offices", "title": "Our offices", "show_map": False, "items": [{"title": "Main office", "address": "Street address, City", "phone": "+000 0 000 0000", "email": "name@example.com"}]}
    sets = {
        "contractor": [hero, about, features, projects, certs, gallery, clients, cta, offices],
        "restaurant": [hero, about, features, gallery, steps, cta, contact],
        "clinic": [hero, features, about, steps, faq_sec(), cta, contact],
        "shop": [hero, features, gallery, about, cta, contact],
        "tech": [hero, features, steps, about, faq_sec(), cta, contact],
        "education": [hero, features, steps, about, faq_sec(), cta, contact],
        "generic": [hero, about, features, steps, cta, contact],
    }[kind]
    if variant % 3 == 1:                     # variant B: lighter, shorter order (about first)
        sets = [sets[0]] + [x for x in sets[1:] if x.get("type") in ("about", "features", "projects", "gallery", "certs")][:5] + [cta, sets[-1]]
    if variant % 3 == 2:                     # variant C: steps/gallery heavy, ends with FAQ
        extra = [x for x in (steps, faq_sec()) if x not in sets]
        sets = sets[:-1] + extra[:1] + [sets[-1]]
    return [dict(x) for x in sets]


def faq_sec():
    return _faq()


def sample_spec(kind, brand, style, variant, multipage):
    secs = sample_sections(kind, brand, variant)
    base = {"brand": brand, "tagline": "Your tagline goes here", "description": f"{brand} - sample description.", "lang": "en", "style": style, "draft": True,
            "nav_cta": {"text": "Contact", "link": "#contact"}, "footer": f"{brand}. All rights reserved."}
    if not multipage:
        base["pages"] = [{"slug": "index", "title": "Home", "sections": secs}]
        return base
    contact_secs = [{"type": "pagehead", "crumb": "Contact", "title": "Contact us", "subtitle": "We would love to hear from you."},
                    {"type": "contact", "title": "Send us a message", "subtitle": "We reply as soon as we can."}]
    about_secs = [{"type": "pagehead", "crumb": "About us", "title": "The company", "subtitle": "Who we are and what we do."},
                  next(x for x in secs + [{"type": "about", "title": "About", "text": ["Sample text."]}] if x["type"] == "about"), {"type": "steps", "title": "How we work", "items": [{"title": "Plan", "text": "Sample text."}, {"title": "Do", "text": "Sample text."}, {"title": "Check", "text": "Sample text."}]}]
    proj = [x for x in secs if x["type"] in ("projects", "gallery")]
    home = list(secs) if any(x["type"] == "contact" for x in secs) else secs + [{"type": "contact", "title": "Get in touch", "subtitle": "We would love to hear from you."}]
    pages = [{"slug": "index", "title": "Home", "sections": home},
             {"slug": "about", "title": "About", "sections": about_secs},
             {"slug": "projects", "title": "Our work", "sections": [{"type": "pagehead", "crumb": "Portfolio", "title": "Our work", "subtitle": "A selection of what we do."}] + (proj or [{"type": "gallery", "title": "Gallery", "items": [{"title": "Image one"}, {"title": "Image two"}, {"title": "Image three"}]}])},
             {"slug": "contact", "title": "Contact", "sections": contact_secs}]
    base["pages"] = pages
    return base


def _slug(t):
    return W.slugify(t)


@tool("DESIGN FIRST: make 3 different DESIGN PREVIEWS (A/B/C) of a website for a customer to choose from, with neutral sample text and a 'design preview' label. "
      "Fast (seconds, no AI model needed). Use when the user says 'make a design / model / sample / mockup of a website first'. The customer picks one, then use choose_design. "
      "Do NOT put real facts in it: the sample text is replaced later.",
      {"business": ("string", "what kind of business, e.g. 'general contracting company in Dubai' (used only to pick the right layout and style)"),
       "name": ("string", "brand/company name shown in the design"),
       "style": ("string", "optional: modern-dark | clean-light | luxury | corporate | nature | playful | construction (default: 3 different styles)"),
       "multipage": ("boolean", "true = Home/About/Work/Contact pages (default true for companies)"),
       "colors": ("string", "optional brand colours as hex, e.g. '#0b5fff,#00c2a8' (accent, accent2)")})
def make_website_design(business, name="Your Brand", style="", multipage=None, colors=""):
    kind = kind_of(business + " " + name)
    multi = (kind in ("contractor", "clinic", "education", "tech")) if multipage is None else bool(multipage)
    styles = [style] * 3 if style else STYLE_FOR[kind]
    cols = re.findall(r"#[0-9a-fA-F]{6}", colors or "")
    base = os.path.join(W.OUT, _slug(name) + "-designs-" + time.strftime("%H%M%S"))
    os.makedirs(base, exist_ok=True)
    made = []
    try:
        for v, letter in enumerate("ABC"):
            spec = sample_spec(kind, name, W.pick_theme(styles[v]), v, multi)
            if cols:
                spec["colors"] = {"accent": cols[0], **({"accent2": cols[1]} if len(cols) > 1 else {})}
            folder = os.path.join(base, f"design_{letter}")
            written, problems = W.build_site(spec, folder)
            made.append((letter, W.pick_theme(styles[v]), problems))
        cards = "".join(
            f'<div class="c"><h2>Design {l}</h2><p>{E_(st)} style</p><div class="f"><iframe src="design_{l}/index.html" loading="lazy" title="Design {l}"></iframe></div>'
            f'<a href="design_{l}/index.html" target="_blank">Open design {l} full size</a></div>' for l, st, _ in made)
        open(os.path.join(base, "choose.html"), "w", encoding="utf-8").write(
            f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E_(name)} - choose a design</title>
<style>body{{margin:0;font:16px system-ui;background:#0f1320;color:#e8ecf5}}header{{padding:28px 32px}}h1{{margin:0 0 6px}}p{{color:#9aa6bd;margin:0}}.g{{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:22px;padding:0 32px 40px}}
.c{{background:#171d30;border:1px solid #27304a;border-radius:14px;padding:18px}}.c h2{{margin:0}}.f{{height:430px;overflow:hidden;border:1px solid #27304a;border-radius:10px;background:#fff;margin:12px 0;position:relative}}iframe{{width:1280px;height:860px;border:0;position:absolute;left:0;top:0;transform-origin:0 0}}a{{color:#7aa2ff}}</style>
<header><h1>{E_(name)}: choose a design</h1><p>Sample text only. Tell SuperAI which one the customer likes (A, B or C) and it will be turned into the real, editable site.</p></header><div class="g">{cards}</div><script>function fit(){{document.querySelectorAll(".f").forEach(function(f){{var k=f.clientWidth/1280;f.style.height=(860*k)+"px";f.firstChild.style.transform="scale("+k+")"}})}}addEventListener("resize",fit);fit()</script>""")
        shutil.make_archive(base, "zip", base)
        try:
            os.startfile(os.path.join(base, "choose.html"))
        except Exception:
            pass
    except Exception as e:
        return f"I could NOT make the designs. Tell Rehan this exact error (do not guess): {type(e).__name__}: {str(e)[:300]}"
    bad = [f"{l}: {'; '.join(p[:2])}" for l, _, p in made if p]
    return (f"3 design previews saved in {base}: design_A, design_B, design_C (styles: {', '.join(st for _, st, _ in made)}); choose.html shows them side by side; "
            f"zip: {base}.zip (send to the customer). Layout kind: {kind}. {'Self-check problems: ' + ' | '.join(bad) if bad else 'Self-check OK.'} "
            f"When the customer picks one, call choose_design with folder='{os.path.basename(base)}' and letter A, B or C.")


def E_(s):
    import html
    return html.escape(str(s or ""))


@tool("After the customer chose a design (A, B or C) from make_website_design: turn it into the real editable website (design label removed). Then open_site_editor to fill it.",
      {"folder": ("string", "the designs folder name returned by make_website_design"), "letter": ("string", "A, B or C"),
       "name": ("string", "optional new folder name for the real site")})
def choose_design(folder, letter="A", name=""):
    base = folder if os.path.isabs(folder) else os.path.join(W.OUT, folder)
    src = os.path.join(base, f"design_{(letter or 'A').upper()}")
    sp = os.path.join(src, "spec.json")
    if not os.path.exists(sp):
        return f"I cannot find design {letter} in {base}."
    try:
        spec = json.load(open(sp, encoding="utf-8"))
        spec["draft"] = False
        slug = _slug(name or spec.get("brand") or "site")
        dst = os.path.join(W.OUT, slug)
        if os.path.exists(dst):
            dst += "-" + time.strftime("%H%M%S")
        os.makedirs(dst, exist_ok=True)
        W.build_site(spec, dst)
        W._zip(dst)
    except Exception as e:
        return f"I could NOT finish the design. Tell Rehan this exact error: {type(e).__name__}: {str(e)[:300]}"
    return (f"Design {letter.upper()} is now the real site: {dst}  (sample text still inside). Next: open_site_editor name='{os.path.basename(dst)}' "
            "to type the real details or press the AI buttons to write them.")
