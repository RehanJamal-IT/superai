"""
DESIGN STUDIO - logos, posters, social posts, banners, business cards and a BRAND KIT, made as clean SVG (vector, any size) + PNG.

Not an AI picture model: the layouts are designed in code (real fonts, exact text, correct colours, no garbled letters), which is
what you want for brand work. Use make_image for artistic pictures.
Output: D:\\SuperAI\\data\\designs\\<name>\\   (SVG always; PNG when Qt/cairosvg can render it).
Honest limits: simple geometric marks and layouts, not hand-drawn illustration; check trademark/legal use of a name and logo yourself.
"""
import hashlib
import html as _h
import json
import math
import os
import re
import time

try:
    from tools.registry import tool
except Exception:
    def tool(*a, **k):
        return lambda f: f

try:
    from core.config import DATA_DIR
except Exception:
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

OUT = os.path.join(DATA_DIR, "designs")
E = lambda s: _h.escape(str(s or ""), quote=True)

STYLES = {   # primary, secondary, dark bg, light bg, text-dark, heading font stack
    "modern": ("#6366f1", "#22d3ee", "#0b0f1a", "#f5f7ff", "#0f172a", "'Segoe UI','Inter',Arial,sans-serif"),
    "luxury": ("#d4af37", "#f0d68a", "#0c0a09", "#faf6ee", "#1c1710", "Georgia,'Playfair Display','Times New Roman',serif"),
    "corporate": ("#0b5fff", "#00a3a3", "#071a33", "#f4f8ff", "#0b1f3a", "'Segoe UI',Arial,sans-serif"),
    "nature": ("#2f855a", "#d69e2e", "#0f2418", "#f4f9f1", "#14281d", "'Segoe UI',Arial,sans-serif"),
    "playful": ("#ff5a5f", "#ffb400", "#1f1a3d", "#fff7e6", "#1f1a3d", "'Trebuchet MS','Segoe UI',Arial,sans-serif"),
    "bold": ("#ef233c", "#2b2d42", "#111111", "#ffffff", "#111111", "Impact,'Arial Black','Segoe UI',sans-serif"),
    "warm": ("#e76f51", "#f4a261", "#2a1710", "#fff4ea", "#2a1710", "Georgia,'Segoe UI',serif"),
    "ocean": ("#0077b6", "#00b4d8", "#03253d", "#eef9ff", "#03253d", "'Segoe UI',Arial,sans-serif"),
}
ALIAS = {"tech": "modern", "dark": "modern", "gold": "luxury", "premium": "luxury", "business": "corporate", "blue": "ocean", "green": "nature",
         "eco": "nature", "fun": "playful", "kids": "playful", "red": "bold", "strong": "bold", "orange": "warm", "coffee": "warm", "minimal": "corporate"}
SIZES = {"square": (1080, 1080), "portrait": (1080, 1350), "story": (1080, 1920), "banner": (1500, 500), "a4": (1240, 1754), "wide": (1920, 1080)}


def pick(style):
    s = (style or "").lower().strip()
    s = ALIAS.get(s, s)
    return STYLES.get(s, STYLES["modern"]), (s if s in STYLES else "modern")


def _hex(c, default):
    c = str(c or "").strip()
    return c if re.fullmatch(r"#[0-9a-fA-F]{6}", c) else default


def lum(h):
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = lum(a), lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def on(h):
    return "#ffffff" if contrast(h, "#ffffff") >= contrast(h, "#111111") else "#111111"


def wrap(text, size, width, factor=0.56):
    words, lines, cur = str(text or "").split(), [], ""
    maxc = max(4, int(width / (size * factor)))
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= maxc:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def balanced(text, size, width, factor=0.56):
    """Wrap, then narrow the width a little so the last line is not a lonely word."""
    lines = wrap(text, size, width, factor)
    w = width
    while len(lines) > 1 and len(lines[-1]) < 0.45 * max(len(l) for l in lines) and w > width * 0.5:
        w *= 0.93
        new = wrap(text, size, w, factor)
        if len(new) > len(lines) + 0:
            break
        lines = new
    return lines


def text_block(lines, x, y, size, fill, weight=700, font="inherit", anchor="start", lh=1.15, extra=""):
    out = ""
    for i, ln in enumerate(lines):
        out += f'<text x="{x}" y="{y + i * size * lh:.0f}" font-size="{size}" fill="{fill}" font-weight="{weight}" font-family="{font}" text-anchor="{anchor}" {extra}>{E(ln)}</text>'
    return out


# ------------------------------------------------------------------ logo marks (64x64 box, centred at 32,32)
def mark(kind, c1, c2, uid):
    g = f'<defs><linearGradient id="g{uid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient></defs>'
    f = f"url(#g{uid})"
    shapes = {
        "rings": f'<circle cx="32" cy="32" r="26" fill="none" stroke="{f}" stroke-width="7"/><circle cx="32" cy="32" r="12" fill="{f}"/>',
        "peaks": f'<path d="M4 54 L24 14 L36 36 L44 24 L60 54 Z" fill="{f}"/>',
        "leaf": f'<path d="M10 54 C10 22 30 8 56 8 C56 36 40 56 10 54 Z" fill="{f}"/><path d="M12 52 L40 24" stroke="#ffffff" stroke-opacity=".6" stroke-width="3" fill="none"/>',
        "bolt": f'<path d="M36 4 L14 36 H30 L26 60 L50 26 H34 Z" fill="{f}"/>',
        "diamond": f'<path d="M32 4 L58 32 L32 60 L6 32 Z" fill="{f}"/><path d="M32 18 L46 32 L32 46 L18 32 Z" fill="#ffffff" fill-opacity=".35"/>',
        "orbit": f'<circle cx="32" cy="32" r="10" fill="{f}"/><ellipse cx="32" cy="32" rx="28" ry="11" fill="none" stroke="{f}" stroke-width="5" transform="rotate(-25 32 32)"/>',
        "hex": f'<path d="M32 4 L56 18 V46 L32 60 L8 46 V18 Z" fill="{f}"/>',
        "wave": f'<path d="M4 38 C14 18 22 18 32 38 S50 58 60 26" fill="none" stroke="{f}" stroke-width="8" stroke-linecap="round"/>',
    }
    return g, shapes.get(kind, shapes["rings"])


KINDS = ["rings", "peaks", "leaf", "bolt", "diamond", "orbit", "hex", "wave"]


def monogram(text, c1, c2, uid, shape):
    ch = (re.findall(r"\w", text or "A") or ["A"])[0].upper()
    g = f'<defs><linearGradient id="m{uid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient></defs>'
    base = {"circle": '<circle cx="32" cy="32" r="30"', "square": '<rect x="2" y="2" width="60" height="60" rx="14"', "shield": '<path d="M32 2 L58 12 V32 C58 46 46 56 32 62 C18 56 6 46 6 32 V12 Z"'}.get(shape, '<circle cx="32" cy="32" r="30"')
    return g, f'{base} fill="url(#m{uid})"/><text x="32" y="44" font-size="34" font-weight="800" text-anchor="middle" fill="{on(c1)}" font-family="Georgia,serif">{E(ch)}</text>'


def logo_svg(name, tagline, style, c1=None, c2=None, symbol="auto", dark=False, mark_only=False):
    (p1, p2, dk, lt, td, font), _ = pick(style)
    c1, c2 = _hex(c1, p1), _hex(c2, p2)
    uid = hashlib.md5((name + c1).encode()).hexdigest()[:6]
    if symbol in ("monogram", "circle", "square", "shield"):
        defs, body = monogram(name, c1, c2, uid, "circle" if symbol == "monogram" else symbol)
    else:
        kind = symbol if symbol in KINDS else KINDS[int(hashlib.md5(name.lower().encode()).hexdigest(), 16) % len(KINDS)]
        defs, body = mark(kind, c1, c2, uid)
    fg = "#ffffff" if dark else td
    bg = dk if dark else "none"
    if mark_only:
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="512" height="512">{defs}{body}</svg>'
    size = 64 if len(name) <= 14 else 52 if len(name) <= 22 else 40
    w = int(290 + len(name) * size * 0.6 + 60)
    tag = f'<text x="270" y="246" font-size="26" fill="{c1}" font-family="{font}" letter-spacing="3">{E((tagline or "").upper()[:40])}</text>' if tagline else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 320" width="{w}" height="320"><rect width="{w}" height="320" fill="{bg}"/>'
            f'{defs}<g transform="translate(40,80) scale(3.2)">{body}</g>'
            f'<text x="270" y="{190 if tagline else 205}" font-size="{size}" font-weight="800" fill="{fg}" font-family="{font}" letter-spacing="-1">{E(name)}</text>{tag}</svg>')


# ------------------------------------------------------------------ poster / social / banner
def poster_svg(title, subtitle, details, style, size, c1=None, c2=None, dark=True):
    (p1, p2, dk, lt, td, font), _ = pick(style)
    c1, c2 = _hex(c1, p1), _hex(c2, p2)
    W, H = SIZES.get(size, SIZES["portrait"])
    wide = W > H * 1.5
    bg = dk if dark else lt
    fg = "#ffffff" if dark else td
    uid = hashlib.md5((title or "").encode()).hexdigest()[:6]
    pad = int(min(W, H) * 0.08)
    tsize = int(min(W * 0.11, H * 0.16)) if not wide else int(H * 0.2)
    tl = balanced(title, tsize, W - 2 * pad - (W * 0.3 if wide else 0), 0.58)
    while (len(tl) > (3 if not wide else 2) or (len(tl) > 1 and len(tl[-1]) < 5)) and tsize > 36:
        tsize = int(tsize * 0.88)
        tl = balanced(title, tsize, W - 2 * pad - (W * 0.3 if wide else 0), 0.58)
    ty = int(H * (0.5 if not wide else 0.42) - len(tl) * tsize * 0.5)
    ssize = int(tsize * 0.38)
    sl = wrap(subtitle, ssize, W - 2 * pad - (W * 0.3 if wide else 0), 0.52)
    sy = int(ty + len(tl) * tsize * 1.15 + ssize * 0.8)
    if wide:
        sy = min(sy, int(H * 0.8 - len(sl) * ssize))
    dsize = max(24, int(min(W, H) * 0.028))
    dl = [d for d in re.split(r"[|\n]", details or "") if d.strip()][:4]
    if wide:
        dl = [" · ".join(d.strip() for d in dl)] if dl else []
    dy = H - pad - (len(dl) - 1) * dsize * 1.6
    shapes = (f'<circle cx="{W * 0.88:.0f}" cy="{H * 0.14:.0f}" r="{min(W, H) * 0.34:.0f}" fill="url(#a{uid})" opacity=".85"/>'
              f'<circle cx="{W * 0.05:.0f}" cy="{H * 0.95:.0f}" r="{min(W, H) * 0.3:.0f}" fill="url(#b{uid})" opacity=".6"/>'
              f'<rect x="{pad}" y="{ty - tsize * 0.95 - 30:.0f}" width="90" height="10" rx="5" fill="{c1}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}"><defs>'
            f'<linearGradient id="a{uid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>'
            f'<linearGradient id="b{uid}" x1="1" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c2}"/><stop offset="1" stop-color="{c1}"/></linearGradient></defs>'
            f'<rect width="{W}" height="{H}" fill="{bg}"/>{shapes}'
            f'{text_block(tl, pad, ty, tsize, fg, 800, font, lh=1.15)}'
            f'{text_block(sl, pad, sy, ssize, c2 if dark else c1, 500, font)}'
            f'{text_block(dl, pad, dy, dsize, fg, 500, font, lh=1.6)}</svg>')


def card_svg(name, role, lines, style, c1=None, c2=None):
    (p1, p2, dk, lt, td, font), _ = pick(style)
    c1, c2 = _hex(c1, p1), _hex(c2, p2)
    ls = [l for l in re.split(r"[|\n]", lines or "") if l.strip()][:5]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 600" width="1050" height="600"><rect width="1050" height="600" fill="{lt}"/>'
            f'<rect x="0" y="0" width="26" height="600" fill="{c1}"/><rect x="26" y="0" width="10" height="600" fill="{c2}"/>'
            f'<text x="90" y="200" font-size="64" font-weight="800" fill="{td}" font-family="{font}">{E(name)}</text>'
            f'<text x="90" y="256" font-size="30" fill="{c1}" font-family="{font}" letter-spacing="2">{E((role or "").upper())}</text>'
            f'{text_block(ls, 90, 380, 28, td, 500, font, lh=1.6)}</svg>')


# ------------------------------------------------------------------ brand kit (HTML + palette.json)
def brandkit(name, tagline, style, c1=None, c2=None, folder=""):
    (p1, p2, dk, lt, td, font), key = pick(style)
    c1, c2 = _hex(c1, p1), _hex(c2, p2)
    pal = [("Primary", c1), ("Secondary", c2), ("Dark", dk), ("Light", lt), ("Text", td)]
    sw = "".join(f'<div class="sw"><div style="background:{h};color:{on(h)}"><b>{n}</b><br>{h}</div><small>text on it: {contrast(h, on(h)):.1f}:1 {"OK" if contrast(h, on(h)) >= 4.5 else "low"}</small></div>' for n, h in pal)
    logo = logo_svg(name, tagline, key, c1, c2)
    logod = logo_svg(name, tagline, key, c1, c2, dark=True)
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(name)} brand kit</title>
<style>body{{margin:0;font:16px/1.6 {font};color:{td};background:{lt}}}.w{{max-width:1000px;margin:auto;padding:40px 24px}}h1{{font-size:44px;margin:0}}h2{{margin:48px 0 14px;color:{c1}}}
.row{{display:flex;gap:16px;flex-wrap:wrap}}.sw{{width:176px}}.sw div{{padding:22px 14px;border-radius:12px;min-height:90px}}.sw small{{color:#666}}.box{{border:1px solid #0002;border-radius:14px;padding:18px;overflow:auto}}
.btn{{display:inline-block;padding:12px 24px;border-radius:10px;background:{c1};color:{on(c1)};font-weight:700;margin-right:10px}}.btn.s{{background:transparent;border:2px solid {c1};color:{c1}}}code{{background:#0001;padding:2px 6px;border-radius:6px}}</style></head><body><div class="w">
<h1>{E(name)}</h1><p>{E(tagline)}</p><h2>Logo</h2><div class="row"><div class="box">{logo}</div><div class="box" style="background:{dk}">{logod}</div></div>
<h2>Colours</h2><div class="row">{sw}</div><h2>Typography</h2><div class="box"><div style="font:800 44px {font}">Heading - {E(name)}</div><div style="font:500 20px {font}">Body text looks like this. The quick brown fox jumps over the lazy dog.</div><p>Font stack: <code>{E(font)}</code> (system fonts, no download needed)</p></div>
<h2>Buttons</h2><span class="btn">Primary action</span><span class="btn s">Secondary</span>
<h2>Rules</h2><ul><li>Keep clear space around the logo equal to the height of its mark.</li><li>Use the primary colour for actions, the secondary for accents only.</li><li>Check text contrast (target 4.5:1 or better).</li><li>CSS: <code>--primary:{c1}; --secondary:{c2}; --dark:{dk}; --light:{lt}; --text:{td};</code></li></ul></div></body></html>"""
    return page, {n.lower(): h for n, h in pal}, logo, logod


# ------------------------------------------------------------------ export
def to_png(svg_path, png_path, width=None):
    """PySide6 (already in SuperAI) -> cairosvg -> None."""
    try:
        from PySide6.QtCore import QByteArray, Qt
        from PySide6.QtGui import QImage, QPainter, QGuiApplication
        from PySide6.QtSvg import QSvgRenderer
        app = QGuiApplication.instance() or QGuiApplication([])
        r = QSvgRenderer(QByteArray(open(svg_path, "rb").read()))
        s = r.defaultSize()
        w = width or s.width()
        h = int(w * s.height() / max(1, s.width()))
        img = QImage(w, h, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        r.render(p)
        p.end()
        return bool(img.save(png_path))
    except Exception:
        pass
    try:
        import cairosvg
        cairosvg.svg2png(url=svg_path, write_to=png_path, output_width=width)
        return True
    except Exception:
        return False


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", (t or "design").lower()).strip("-")[:40] or "design"


@tool("MAKE A DESIGN as clean vector SVG + PNG: logo, poster, social post (square/portrait/story), banner, flyer (a4), business card, or a full BRAND KIT "
      "(logo + colours + fonts + buttons page). Exact text, no garbled letters. kind = logo | poster | social | banner | flyer | card | brandkit | all. "
      "Not for artistic pictures (use make_image).",
      {"kind": ("string", "logo | poster | social | banner | flyer | card | brandkit | all (all = logo + brand kit + social + banner + card)"),
       "name": ("string", "brand / business / event name"),
       "text": ("string", "poster/social headline (default = name)"),
       "subtitle": ("string", "tagline or sub line"),
       "details": ("string", "small lines at the bottom separated by | (date | place | phone | website)"),
       "style": ("string", "modern | luxury | corporate | nature | playful | bold | warm | ocean (default modern)"),
       "colors": ("string", "optional two hex colours, e.g. '#0b5fff,#00c2a8'"),
       "symbol": ("string", "logo mark: auto | rings | peaks | leaf | bolt | diamond | orbit | hex | wave | monogram | shield"),
       "size": ("string", "social/poster size: square | portrait | story | wide | a4 (default portrait)"),
       "dark": ("boolean", "dark background (default true)")})
def make_design(kind="all", name="My Brand", text="", subtitle="", details="", style="modern", colors="", symbol="auto", size="portrait", dark=True):
    kind = (kind or "all").lower()
    cols = re.findall(r"#[0-9a-fA-F]{6}", colors or "")
    c1 = cols[0] if cols else None
    c2 = cols[1] if len(cols) > 1 else None
    folder = os.path.join(OUT, slug(name) + "-" + time.strftime("%H%M%S"))
    os.makedirs(folder, exist_ok=True)
    made, png_ok = [], False

    def save(fn, svg, width=None):
        nonlocal png_ok
        p = os.path.join(folder, fn)
        open(p, "w", encoding="utf-8").write(svg)
        made.append(fn)
        if to_png(p, p[:-4] + ".png", width):
            png_ok = True
            made.append(fn[:-4] + ".png")
    try:
        if kind in ("logo", "all", "brandkit"):
            save("logo.svg", logo_svg(name, subtitle, style, c1, c2, symbol), 1600)
            save("logo_dark.svg", logo_svg(name, subtitle, style, c1, c2, symbol, dark=True), 1600)
            save("icon.svg", logo_svg(name, subtitle, style, c1, c2, symbol, mark_only=True), 512)
        if kind in ("brandkit", "all"):
            page, pal, _, _ = brandkit(name, subtitle, style, c1, c2)
            open(os.path.join(folder, "brandkit.html"), "w", encoding="utf-8").write(page)
            open(os.path.join(folder, "palette.json"), "w").write(json.dumps(pal, indent=1))
            made += ["brandkit.html", "palette.json"]
        if kind in ("poster", "social", "flyer"):
            sz = "a4" if kind == "flyer" else (size if size in SIZES else "portrait")
            save(f"{kind}.svg", poster_svg(text or name, subtitle, details, style, sz, c1, c2, dark))
        if kind == "all":
            save("social_square.svg", poster_svg(text or name, subtitle, details, style, "square", c1, c2, dark))
            save("social_story.svg", poster_svg(text or name, subtitle, details, style, "story", c1, c2, dark))
        if kind in ("banner", "all"):
            save("banner.svg", poster_svg(text or name, subtitle, details, style, "banner", c1, c2, dark))
        if kind in ("card", "all"):
            save("business_card.svg", card_svg(name, subtitle, details, style, c1, c2))
        if not made:
            return "Unknown kind. Use: logo | poster | social | banner | flyer | card | brandkit | all."
        try:
            first = next((m for m in made if m.endswith((".png", ".html", ".svg"))), None)
            os.startfile(os.path.join(folder, "brandkit.html" if "brandkit.html" in made else first))
        except Exception:
            pass
    except Exception as e:
        return f"I could NOT make the design. Tell Rehan this exact error (do not guess): {type(e).__name__}: {str(e)[:300]}"
    return (f"Design saved in {folder}: {', '.join(made)}. SVG is vector (scales to any size, open in browser/Inkscape/Illustrator)."
            + ("" if png_ok else " PNG export was not possible here (SVG files are complete)."))
