"""
3D MODEL MAKER - SuperAI builds a 3D object from your description and saves STL (3D printing), OBJ and GLB (web / Blender / AR),
plus a preview picture and a viewer page you can rotate with the mouse.

How: the AI brain describes the object as a list of PARTS (box, cylinder, cone, sphere, torus, lathe = vase/cup/column, prism, with
position / rotation / colour and repeat/radial copies). Code turns the parts into exact triangles. So you get clean, measurable geometry
(table, chair, house, vase, cup holder, phone stand, gear-like rings, tower, lamp ...), NOT a sculpted or organic shape (no faces,
animals, people). Units are millimetres, Y is up.

Output: D:\\SuperAI\\data\\models3d\\<name>\\  model.stl  model.obj  model.mtl  model.glb  preview.png  viewer.html  spec.json
Honest limits: parts overlap instead of being fused into one solid (slicers such as Cura/PrusaSlicer/Bambu Studio print that fine, CAD may
want a boolean union); check sizes and strength before printing; thin parts can break.
"""
import base64
import json
import math
import os
import re
import struct
import time

import numpy as np

try:
    from tools.registry import tool
except Exception:
    def tool(*a, **k):
        return lambda f: f

try:
    from core.config import DATA_DIR
except Exception:
    DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

OUT = os.path.join(DATA_DIR, "models3d")
SEG = 48


# ------------------------------------------------------------------ primitives -> (verts Nx3, faces Mx3)
def box(size):
    x, y, z = [s / 2 for s in size]
    v = np.array([[-x, -y, -z], [x, -y, -z], [x, y, -z], [-x, y, -z], [-x, -y, z], [x, -y, z], [x, y, z], [-x, y, z]], float)
    f = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [2, 3, 7], [2, 7, 6], [1, 2, 6], [1, 6, 5], [3, 0, 4], [3, 4, 7]])
    return v, f


def lathe(profile, seg=SEG, cap=True):
    """profile = [(radius, y), ...] bottom to top, revolved around the Y axis."""
    prof = [(max(0.0, float(r)), float(y)) for r, y in profile]
    n = len(prof)
    v = [(r * math.cos(2 * math.pi * k / seg), y, r * math.sin(2 * math.pi * k / seg)) for (r, y) in prof for k in range(seg)]
    f = []
    for i in range(n - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            c, d = (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg
            f += [[a, c, b], [b, c, d]]
    if cap:
        for idx, (r, y) in ((0, prof[0]), (n - 1, prof[-1])):
            if r > 1e-6:
                ci = len(v)
                v.append((0.0, y, 0.0))
                for k in range(seg):
                    a, b = idx * seg + k, idx * seg + (k + 1) % seg
                    f.append([ci, a, b] if idx == 0 else [ci, b, a])
    return np.array(v, float), np.array(f)


def cylinder(r, h, r2=None):
    return lathe([(r, -h / 2), (r if r2 is None else r2, h / 2)])


def sphere(r):
    prof = [(r * math.sin(math.pi * i / 20), -r * math.cos(math.pi * i / 20)) for i in range(21)]
    return lathe(prof, cap=False)


def torus(R, r, seg=SEG, tube=20):
    v, f = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for j in range(tube):
            b = 2 * math.pi * j / tube
            rr = R + r * math.cos(b)
            v.append((rr * math.cos(a), r * math.sin(b), rr * math.sin(a)))
    for i in range(seg):
        for j in range(tube):
            a, b = i * tube + j, i * tube + (j + 1) % tube
            c, d = ((i + 1) % seg) * tube + j, ((i + 1) % seg) * tube + (j + 1) % tube
            f += [[a, b, c], [b, d, c]]
    return np.array(v, float), np.array(f)


def prism(points, h):
    """Extrude a 2D polygon [(x,z),...] (counter-clockwise from above) upward by h, centred on y."""
    p = np.array(points, float)
    n = len(p)
    v = np.vstack([np.c_[p[:, 0], np.full(n, -h / 2), p[:, 1]], np.c_[p[:, 0], np.full(n, h / 2), p[:, 1]]])
    f = []
    for i in range(n):
        j = (i + 1) % n
        f += [[i, j, n + j], [i, n + j, n + i]]
    for i in range(1, n - 1):                       # fan caps (convex polygons)
        f.append([0, i + 1, i])
        f.append([n, n + i, n + i + 1])
    return v, np.array(f)[:, ::-1]


def wedge(size):
    x, y, z = size
    return prism([(-x / 2, -z / 2), (x / 2, -z / 2), (-x / 2, z / 2)], y)


def rot_matrix(rx, ry, rz):
    a, b, c = [math.radians(t) for t in (rx, ry, rz)]
    ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
    Rx = np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]])
    Ry = np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
    Rz = np.array([[cc, -sc, 0], [sc, cc, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def num(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d


def vec(x, n=3, d=0.0):
    try:
        x = [num(i, d) for i in x][:n]
    except Exception:
        x = []
    return x + [d] * (n - len(x))


def make_part(p):
    t = str(p.get("type", "box")).lower()
    if t in ("box", "cube", "block", "slab"):
        v, f = box([max(0.1, s) for s in vec(p.get("size", [10, 10, 10]), 3, 10)])
    elif t in ("cylinder", "tube", "rod", "disc"):
        v, f = cylinder(max(0.1, num(p.get("radius", 5), 5)), max(0.1, num(p.get("height", 10), 10)))
    elif t == "cone":
        v, f = cylinder(max(0.1, num(p.get("radius", 5), 5)), max(0.1, num(p.get("height", 10), 10)), r2=0.0)
    elif t in ("frustum", "taper"):
        v, f = cylinder(max(0.1, num(p.get("radius", 5), 5)), max(0.1, num(p.get("height", 10), 10)), r2=max(0.0, num(p.get("radius2", 2), 2)))
    elif t in ("sphere", "ball", "dome"):
        v, f = sphere(max(0.1, num(p.get("radius", 5), 5)))
        if t == "dome":
            keep = v[:, 1] >= -1e-6
            v = v.copy(); v[~keep, 1] = 0.0
    elif t in ("torus", "ring", "donut"):
        v, f = torus(max(0.2, num(p.get("radius", 10), 10)), max(0.1, num(p.get("tube", 2), 2)))
    elif t in ("lathe", "vase", "revolve"):
        prof = p.get("profile") or [[10, 0], [12, 10], [8, 30], [10, 40]]
        v, f = lathe([vec(q, 2) for q in prof][:60])
    elif t in ("prism", "extrude", "polygon"):
        pts = [vec(q, 2) for q in (p.get("points") or [[-5, -5], [5, -5], [0, 6]])][:40]
        v, f = prism(pts, max(0.1, num(p.get("height", 10), 10)))
    elif t == "wedge":
        v, f = wedge([max(0.1, s) for s in vec(p.get("size", [10, 10, 10]), 3, 10)])
    elif t in ("pyramid",):
        s = max(0.1, num(p.get("size", 10), 10)); h = max(0.1, num(p.get("height", 10), 10))
        v, f = lathe([(s / math.sqrt(2), -h / 2), (0, h / 2)], seg=4)
        v = v @ rot_matrix(0, 45, 0).T
    else:
        raise ValueError(f"unknown part type '{t}'")
    sc = vec(p.get("scale", [1, 1, 1]), 3, 1.0)
    v = v * np.array(sc)
    v = v @ rot_matrix(*vec(p.get("rot", [0, 0, 0]))).T + np.array(vec(p.get("pos", [0, 0, 0])))
    return v, f


def instances(p):
    """repeat: {count, offset:[x,y,z]}  |  radial: {count, axis:'y', radius?}  |  mirror:'x'|'z'"""
    base_v, base_f = make_part(p)
    out = [(base_v, base_f)]
    rp = p.get("repeat")
    if isinstance(rp, dict):
        c = int(max(1, min(60, num(rp.get("count", 1), 1))))
        off = np.array(vec(rp.get("offset", [0, 0, 0])))
        out = [(base_v + off * i, base_f) for i in range(c)]
    rd = p.get("radial")
    if isinstance(rd, dict):
        c = int(max(1, min(72, num(rd.get("count", 1), 1))))
        ax = str(rd.get("axis", "y")).lower()
        res = []
        for i in range(c):
            ang = 360.0 * i / c
            R = rot_matrix(ang if ax == "x" else 0, ang if ax == "y" else 0, ang if ax == "z" else 0)
            res.append((out[0][0] @ R.T, base_f))
        out = res
    mir = p.get("mirror")
    if mir in ("x", "z", "xz"):
        more = []
        for v, f in out:
            for axis in (mir if mir != "xz" else "xz"):
                m = v.copy(); m[:, 0 if axis == "x" else 2] *= -1
                more.append((m, f[:, ::-1]))
        out += more
    return out


def hexrgb(c, default="#b0b7c3"):
    c = str(c or "")
    return c if re.fullmatch(r"#[0-9a-fA-F]{6}", c) else default


def build(spec):
    """-> list of (verts, faces, colorhex, name)"""
    parts = []
    for i, p in enumerate((spec.get("parts") or [])[:120]):
        col = hexrgb(p.get("color"))
        for v, f in instances(p):
            parts.append((v, f, col, str(p.get("name", f"part{i}"))))
    if not parts:
        raise ValueError("the model has no parts")
    return parts


def stats(parts):
    allv = np.vstack([p[0] for p in parts])
    mn, mx = allv.min(0), allv.max(0)
    vol = 0.0
    tris = 0
    for v, f, _, _ in parts:
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        vol += float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)
        tris += len(f)
    return mn, mx, abs(vol), tris


# ------------------------------------------------------------------ exporters
def normals(v, f):
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    ln = np.linalg.norm(n, axis=1)[:, None]
    return n / np.where(ln == 0, 1, ln)


def write_stl(parts, path, name="model"):
    V = np.vstack([v[f] for v, f, _, _ in parts])               # (T,3,3)
    tri = V.reshape(-1, 3, 3)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1)[:, None]
    n = n / np.where(ln == 0, 1, ln)
    # STL convention is Z-up: convert from our Y-up (x, y, z) -> (x, -z, y)
    conv = lambda a: np.stack([a[..., 0], -a[..., 2], a[..., 1]], axis=-1)
    tri, n = conv(tri), conv(n)
    with open(path, "wb") as fh:
        fh.write(name.encode()[:80].ljust(80, b" "))
        fh.write(struct.pack("<I", len(tri)))
        rec = np.zeros(len(tri), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        rec["n"], rec["v"] = n, tri
        fh.write(rec.tobytes())


def write_obj(parts, path):
    base = path[:-4]
    cols = {}
    with open(path, "w") as fh:
        fh.write(f"mtllib {os.path.basename(base)}.mtl\n")
        off = 1
        for i, (v, f, c, nm) in enumerate(parts):
            cols.setdefault(c, f"m{len(cols)}")
            fh.write(f"o {re.sub(r'[^A-Za-z0-9_]', '_', nm)}_{i}\nusemtl {cols[c]}\n")
            fh.write("".join(f"v {a:.4f} {b:.4f} {d:.4f}\n" for a, b, d in v))
            fh.write("".join(f"f {a + off} {b + off} {d + off}\n" for a, b, d in f))
            off += len(v)
    with open(base + ".mtl", "w") as fh:
        for c, m in cols.items():
            r, g, b = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            fh.write(f"newmtl {m}\nKd {r:.3f} {g:.3f} {b:.3f}\nKa 0 0 0\nKs 0.2 0.2 0.2\nNs 30\n\n")


def write_glb(parts, path, scale=0.001):
    pos, nor, col, idx = [], [], [], []
    off = 0
    for v, f, c, _ in parts:
        tri = v[f].reshape(-1, 3)
        n = np.repeat(normals(v, f), 3, axis=0)
        rgb = np.array([int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)] + [1.0])
        pos.append(tri * scale); nor.append(n); col.append(np.tile(rgb, (len(tri), 1)))
        idx.append(np.arange(off, off + len(tri))); off += len(tri)
    P = np.vstack(pos).astype("<f4"); N = np.vstack(nor).astype("<f4"); C = np.vstack(col).astype("<f4"); I = np.concatenate(idx).astype("<u4")
    blobs = [P.tobytes(), N.tobytes(), C.tobytes(), I.tobytes()]
    offs, o = [], 0
    for b in blobs:
        offs.append(o); o += len(b)
    binb = b"".join(blobs)
    mn, mx = P.min(0).tolist(), P.max(0).tolist()
    g = {"asset": {"version": "2.0", "generator": "SuperAI"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
         "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2}, "indices": 3, "material": 0}]}],
         "materials": [{"pbrMetallicRoughness": {"metallicFactor": 0.05, "roughnessFactor": 0.65}}],
         "buffers": [{"byteLength": len(binb)}],
         "bufferViews": [{"buffer": 0, "byteOffset": offs[i], "byteLength": len(blobs[i]), "target": 34963 if i == 3 else 34962} for i in range(4)],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(P), "type": "VEC3", "min": mn, "max": mx},
                       {"bufferView": 1, "componentType": 5126, "count": len(N), "type": "VEC3"},
                       {"bufferView": 2, "componentType": 5126, "count": len(C), "type": "VEC4"},
                       {"bufferView": 3, "componentType": 5125, "count": len(I), "type": "SCALAR"}]}
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    binb += b"\0" * ((4 - len(binb) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(binb)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, total))
        fh.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        fh.write(struct.pack("<II", len(binb), 0x004E4942) + binb)


def _subdivide(tri, fc, limit):
    """Split big triangles into 4 until every edge is short: needed so the simple painter's-algorithm preview sorts correctly."""
    for _ in range(5):
        e = np.maximum.reduce([np.linalg.norm(tri[:, 1] - tri[:, 0], axis=1), np.linalg.norm(tri[:, 2] - tri[:, 1], axis=1),
                               np.linalg.norm(tri[:, 0] - tri[:, 2], axis=1)])
        big = e > limit
        if not big.any():
            break
        t = tri[big]
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
        new = np.concatenate([np.stack(x, 1) for x in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
        tri = np.concatenate([tri[~big], new])
        fc = np.concatenate([fc[~big], np.tile(fc[big], (4, 1))])
    return tri, fc


def write_preview(parts, path, title=""):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    except Exception:
        return False
    allv = np.vstack([p[0] for p in parts])
    mn, mx = allv.min(0), allv.max(0)
    ctr, rad = (mn + mx) / 2, float((mx - mn).max()) / 2 or 1
    light = np.array([0.4, 0.8, 0.5]); light /= np.linalg.norm(light)
    fig = plt.figure(figsize=(12, 4.2), dpi=110, facecolor="#10131c")
    for k, (el, az) in enumerate(((22, -55), (22, 35), (82, -90))):
        ax = fig.add_subplot(1, 3, k + 1, projection="3d")
        ax.set_facecolor("#10131c")
        T, FC = [], []
        for v, f, c, _ in parts:                       # ONE collection -> matplotlib sorts all triangles by depth together
            tri = v[f]
            n = normals(v, f)
            sh = 0.35 + 0.65 * np.clip(n @ light, 0, 1)
            base = np.array([int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)])
            FC.append(np.clip(sh[:, None] * base[None, :], 0, 1))
            T.append(np.stack([tri[..., 0], -tri[..., 2], tri[..., 1]], axis=-1))   # our Y-up -> matplotlib Z-up
        TT, FF = _subdivide(np.vstack(T), np.vstack(FC), rad / 7)
        ax.add_collection3d(Poly3DCollection(TT, facecolors=FF, edgecolors=FF, linewidths=0.3))
        c2 = np.array([ctr[0], -ctr[2], ctr[1]])
        ax.set_xlim(c2[0] - rad, c2[0] + rad); ax.set_ylim(c2[1] - rad, c2[1] + rad); ax.set_zlim(c2[2] - rad, c2[2] + rad)
        ax.set_box_aspect((1, 1, 1)); ax.view_init(el, az); ax.set_axis_off()
    if title:
        fig.suptitle(title, color="white", fontsize=13)
    fig.tight_layout()
    fig.savefig(path, facecolor=fig.get_facecolor())
    plt.close(fig)
    return True


def write_viewer(glb_path, html_path, title):
    b64 = base64.b64encode(open(glb_path, "rb").read()).decode()
    open(html_path, "w", encoding="utf-8").write(f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<script type="module" src="https://cdn.jsdelivr.net/npm/@google/model-viewer@3.5.0/dist/model-viewer.min.js"></script>
<style>html,body{{margin:0;height:100%;background:#10131c;color:#cfd6e6;font-family:system-ui}}model-viewer{{width:100%;height:100%;--poster-color:#10131c}}p{{position:fixed;left:14px;bottom:10px;margin:0;font-size:13px;opacity:.7}}</style></head>
<body><model-viewer src="data:model/gltf-binary;base64,{b64}" camera-controls auto-rotate shadow-intensity="1" exposure="1.1" alt="{title}"></model-viewer>
<p>{title} - drag to rotate, scroll to zoom (needs internet once for the viewer script)</p></body></html>""")


# ------------------------------------------------------------------ AI part
GUIDE = """You design 3D objects as a list of PARTS. Units millimetres, Y is UP, X right, Z toward the viewer. Origin at the centre of the base; the object sits on y=0..height
(so a part with height h standing on the floor has pos y = h/2).
Part types and fields:
 box {size:[x,y,z]}   cylinder {radius,height}   cone {radius,height}   frustum {radius,radius2,height}   sphere {radius}   dome {radius}
 torus {radius,tube}   lathe {profile:[[radius,y],...] bottom->top}  (vases, cups, bottles, columns, lamp bases, bowls)
 prism {points:[[x,z],...] convex counter-clockwise, height}   wedge {size}   pyramid {size,height}
Every part: pos:[x,y,z], rot:[rx,ry,rz] degrees (optional), scale (optional), color:"#rrggbb", name.
Copies: "repeat":{"count":n,"offset":[dx,dy,dz]} (stairs, fence, shelves)  |  "radial":{"count":n,"axis":"y"} (gear teeth, spokes, columns around a circle; put pos at the radius)
        |  "mirror":"x" or "z" or "xz" (symmetry, e.g. table legs).
Return ONLY JSON: {"name":"short name","parts":[ ... ]}. Use 5-60 parts, realistic proportions, real-world size unless told otherwise, a pleasant colour per material.
Parts should touch or overlap slightly so everything is connected (printable). Do not use organic shapes (faces, animals, people): build simple geometric versions instead."""


def _ask(desc, size_hint):
    from core.config import config
    from core.llm import OllamaProvider
    prov = OllamaProvider(config.get("local_model") or "aibrain", think=False)
    last = ""
    for k in range(2):
        user = f"Object: {desc}\nSize wish: {size_hint or 'natural real-world size'}"
        if k:
            user += "\n\nYour last answer was not valid JSON. Return ONLY the JSON object."
        out = prov.chat([{"role": "system", "content": GUIDE}, {"role": "user", "content": user}], temperature=0.4)["content"]
        out = re.sub(r"<think>.*?</think>", "", out or "", flags=re.S)
        m = re.search(r"\{.*\}", out, flags=re.S)
        last = out
        if m:
            s = m.group(0)
            for cand in (s, re.sub(r",\s*([}\]])", r"\1", s)):
                try:
                    return json.loads(cand)
                except Exception:
                    pass
    raise ValueError("the AI did not return a valid model description: " + last[:160])


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", (t or "model").lower()).strip("-")[:40] or "model"


def export(spec, folder, title):
    os.makedirs(folder, exist_ok=True)
    parts = build(spec)
    write_stl(parts, os.path.join(folder, "model.stl"), title)
    write_obj(parts, os.path.join(folder, "model.obj"))
    write_glb(parts, os.path.join(folder, "model.glb"))
    prev = write_preview(parts, os.path.join(folder, "preview.png"), title)
    write_viewer(os.path.join(folder, "model.glb"), os.path.join(folder, "viewer.html"), title)
    json.dump(spec, open(os.path.join(folder, "spec.json"), "w"), indent=1)
    return parts, prev


@tool("MAKE A 3D MODEL from a description and save STL (3D printing), OBJ, GLB, a preview picture and a rotatable viewer page. "
      "Good for geometric objects: furniture, houses, towers, vases, cups, lamp bases, phone stands, shelves, simple mechanical shapes. "
      "NOT for organic shapes (faces, animals, people). Units mm. Use edit_3d_model to change it.",
      {"description": ("string", "what to build, with size if important, e.g. 'phone stand for a 7 inch phone, angled 65 degrees, with a cable slot'"),
       "size": ("string", "optional overall size, e.g. '120 mm tall' or 'real-world size'"),
       "name": ("string", "optional file name"),
       "spec_json": ("string", "optional: the parts JSON written by you (skips the internal AI step)")})
def make_3d_model(description, size="", name="", spec_json=""):
    description = (description or "").strip()
    if not description and not spec_json:
        return "Tell me what 3D object to build."
    t0 = time.time()
    try:
        spec = json.loads(spec_json) if spec_json else _ask(description, size)
        title = name or spec.get("name") or description[:40]
        folder = os.path.join(OUT, slug(title) + "-" + time.strftime("%H%M%S"))
        parts, prev = export(spec, folder, title)
        mn, mx, vol, tris = stats(parts)
        dims = mx - mn
        try:
            os.startfile(os.path.join(folder, "preview.png" if prev else "viewer.html"))
        except Exception:
            pass
    except Exception as e:
        return f"I could NOT build the 3D model. Tell Rehan this exact error (do not guess): {type(e).__name__}: {str(e)[:300]}"
    return (f"3D model saved in {folder}: model.stl (print), model.obj, model.glb, viewer.html (rotate with the mouse), "
            f"{'preview.png, ' if prev else ''}spec.json. Size {dims[0]:.0f} x {dims[2]:.0f} x {dims[1]:.0f} mm (W x D x H), {tris} triangles, "
            f"about {vol / 1000:.1f} cm3 of material (rough: overlapping parts are counted twice). Parts overlap instead of being fused: slicers print this fine. "
            "Check size, wall thickness and stability before printing.")


@tool("CHANGE a 3D model made by make_3d_model (taller, add a handle, different colours, scale ...).",
      {"folder": ("string", "folder name or full path of the model"), "change": ("string", "what to change")})
def edit_3d_model(folder, change):
    path = folder if os.path.isabs(folder) else os.path.join(OUT, folder)
    sp = os.path.join(path, "spec.json")
    if not os.path.exists(sp):
        return f"No model folder '{folder}'. Existing: " + ", ".join(sorted(os.listdir(OUT))[-8:] if os.path.isdir(OUT) else [])
    try:
        spec = json.load(open(sp))
        new = _ask(f"EDIT this existing object, return the COMPLETE updated JSON. Current JSON: {json.dumps(spec)}. Change requested: {change}", "keep size unless the change says otherwise")
        parts, prev = export(new, path, new.get("name") or spec.get("name") or "model")
        mn, mx, vol, tris = stats(parts)
    except Exception as e:
        return f"I could NOT change the model. Tell Rehan this exact error: {type(e).__name__}: {str(e)[:300]}"
    d = mx - mn
    return f"Model updated in {path}: {d[0]:.0f} x {d[2]:.0f} x {d[1]:.0f} mm, {tris} triangles."
