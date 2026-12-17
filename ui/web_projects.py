"""
🌐 WEBSITE PROJECTS - every website SuperAI made is a PROJECT you can open again, change, version and publish.

  left : all website projects (data\\websites\\<name>) with status (Design / Waiting for approval / Approved / Live)
  right: Overview (client, domain, status, hosting, notes) - Pages & services - Versions (restore any earlier version) - Publish
  tools: New website (pro / corporate / landing, reference site, software, AI pictures), Preview, Visual editor, AI change,
         Add service, Software (booking, shop ...), AI pictures, Hosting zip, Open folder, Duplicate, Use in chat
"""
import datetime as dt
import json
import os
import re
import shutil
import threading
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem, QLabel, QPushButton,
                               QTabWidget, QFormLayout, QLineEdit, QComboBox, QPlainTextEdit, QMessageBox, QInputDialog,
                               QDialog, QDialogButtonBox, QCheckBox, QTreeWidget, QTreeWidgetItem, QGridLayout, QSplitter)

STATUSES = ["Design", "Waiting for approval", "Approved", "Building", "Live", "Paused"]
SOFT = [("booking", "Online booking"), ("shop", "Shop + orders"), ("quote", "Quotation requests"), ("jobs", "Careers + CV"),
        ("tickets", "Support tickets"), ("blog", "Blog / news"), ("portfolio", "Project portfolio"), ("newsletter", "Newsletter")]


def _W():
    from tools import web_studio
    return web_studio


def _folder(name):
    return os.path.join(_W().OUT, name)


def _load_spec(folder):
    with open(os.path.join(folder, "spec.json"), encoding="utf-8") as f:
        return json.load(f)


def _meta(folder):
    p = os.path.join(folder, "project.json")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_meta(folder, m):
    with open(os.path.join(folder, "project.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)


def snapshot(folder, note=""):
    """Same format as the visual editor's history (.history/<time>.json + .note)."""
    d = os.path.join(folder, ".history")
    os.makedirs(d, exist_ok=True)
    name = time.strftime("%Y%m%d-%H%M%S") + ".json"
    try:
        shutil.copy2(os.path.join(folder, "spec.json"), os.path.join(d, name))
        if note:
            with open(os.path.join(d, name + ".note"), "w", encoding="utf-8") as f:
                f.write(note)
    except Exception:
        pass


def rebuild(folder, spec=None):
    W = _W()
    spec = spec or _load_spec(folder)
    ctx = {}
    if os.path.exists(os.path.join(folder, "assets", "hero.jpg")):
        ctx["hero_img"] = "assets/hero.jpg"
    if os.path.exists(os.path.join(folder, "assets", "about.jpg")):
        ctx["about_img"] = "assets/about.jpg"
    written, problems = W.build_site(spec, folder, ctx)
    W._zip(folder)
    return written, problems


def list_projects():
    out = []
    base = _W().OUT
    if not os.path.isdir(base):
        return out
    for n in os.listdir(base):
        f = os.path.join(base, n)
        if os.path.isfile(os.path.join(f, "spec.json")):
            try:
                spec = _load_spec(f)
            except Exception:
                continue
            out.append({"name": n, "folder": f, "spec": spec, "meta": _meta(f),
                        "mtime": os.path.getmtime(os.path.join(f, "spec.json"))})
    return sorted(out, key=lambda x: -x["mtime"])


class _Bg:
    """run fn in a thread, call done(result_or_exception) on the UI thread"""
    keep = []

    def __init__(self, fn, done):
        box = {}

        def work():
            try:
                box["r"] = fn()
            except Exception as e:
                box["r"] = e
        threading.Thread(target=work, daemon=True).start()
        t = QTimer()
        _Bg.keep.append(t)

        def chk():
            if "r" in box:
                t.stop()
                _Bg.keep.remove(t)
                done(box["r"])
        t.timeout.connect(chk)
        t.start(300)


# ===================================================================================== dialogs
class NewSiteDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🆕 New website project")
        self.resize(640, 560)
        f = QFormLayout(self)
        self.brief = QPlainTextEdit()
        self.brief.setPlaceholderText("What is the business, what does it sell / offer, who are the customers, REAL facts: phone, WhatsApp, "
                                      "email, branches + addresses, years, prices, colours. Example: 'PrintHub - printing, embroidery and "
                                      "photo studio, 12 branches in Dubai and Sharjah, open 24/7, WhatsApp +9715...'")
        self.name = QLineEdit()
        self.kind = QComboBox()
        self.kind.addItems(["pro - big company / services / shop (top bar, search, mega menu, slider, catalogue + service pages)",
                            "corporate - company / contractor (projects, certificates, offices)",
                            "landing - one long page", "auto - SuperAI decides"])
        self.style = QComboBox()
        self.style.addItems(["(AI chooses)", "corporate", "modern-dark", "clean-light", "luxury", "construction", "nature", "playful"])
        self.ref = QLineEdit()
        self.ref.setPlaceholderText("optional: https://... a website whose LAYOUT you like (its text is never copied)")
        self.soft = QComboBox()
        self.soft.addItems(["auto - add software the business needs", "none - only the website", "choose..."])
        self.pics = QCheckBox("Make AI pictures for slider / tiles / services (local picture model, a few minutes)")
        f.addRow("Business & facts", self.brief)
        f.addRow("Brand name", self.name)
        f.addRow("Type", self.kind)
        f.addRow("Colours / style", self.style)
        f.addRow("Like this site", self.ref)
        f.addRow("Software inside", self.soft)
        f.addRow(self.pics)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Build website")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        soft = self.soft.currentText().split(" ")[0]
        if soft == "choose...":
            items = [k for k, _ in SOFT]
            txt, ok = QInputDialog.getText(self, "Software", "Which parts? (" + ", ".join(items) + ")", text="booking, shop")
            soft = txt if ok else "auto"
        st = self.style.currentText()
        return dict(brief=self.brief.toPlainText().strip(), name=self.name.text().strip(),
                    kind=self.kind.currentText().split(" ")[0], style="" if st.startswith("(") else st,
                    reference_url=self.ref.text().strip(), software=soft, images=self.pics.isChecked())


class ServiceDialog(QDialog):
    def __init__(self, parent=None, cats=()):
        super().__init__(parent)
        self.setWindowTitle("➕ Add service / product")
        self.resize(560, 520)
        f = QFormLayout(self)
        self.title = QLineEdit()
        self.cat = QComboBox()
        self.cat.setEditable(True)
        self.cat.addItems(list(cats))
        self.icon = QLineEdit("✦")
        self.short = QLineEdit()
        self.desc = QPlainTextEdit()
        self.feats = QPlainTextEdit()
        self.feats.setPlaceholderText("one feature per line")
        self.price = QLineEdit()
        self.price.setPlaceholderText("optional, e.g. from AED 49")
        self.ai = QCheckBox("Let the AI write the description, features and FAQ from the title (you can change it later)")
        for lab, w in (("Name", self.title), ("Category", self.cat), ("Icon (emoji)", self.icon), ("One line", self.short),
                       ("Description", self.desc), ("Features", self.feats), ("Price", self.price)):
            f.addRow(lab, w)
        f.addRow(self.ai)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def item(self):
        it = {"title": self.title.text().strip(), "category": self.cat.currentText().strip(), "icon": self.icon.text().strip(),
              "short": self.short.text().strip()}
        if self.desc.toPlainText().strip():
            it["description"] = [p.strip() for p in self.desc.toPlainText().split("\n\n") if p.strip()]
        feats = [x.strip() for x in self.feats.toPlainText().splitlines() if x.strip()]
        if feats:
            it["features"] = feats
        if self.price.text().strip():
            it["price"] = self.price.text().strip()
        return it


# ===================================================================================== main window
class WebProjectsWindow(QWidget):
    def __init__(self, main=None):
        super().__init__()
        self.main = main
        self.setWindowTitle("🌐 Website Projects - SuperAI")
        self.resize(1250, 800)
        self.cur = None
        lay = QVBoxLayout(self)

        # toolbar
        grid = QGridLayout()
        buttons = [("🆕 New website", self.new_site), ("▶ Preview", self.preview), ("✏ Visual editor", self.visual),
                   ("🧠 AI change…", self.ai_change), ("➕ Add service", self.add_service), ("📄 Add page…", self.add_page),
                   ("🧩 Software…", self.software), ("🎨 AI pictures", self.pictures), ("📦 Hosting zip", self.hosting),
                   ("📁 Open folder", self.open_folder), ("⧉ Duplicate", self.duplicate), ("💬 Use in chat", self.use_chat)]
        for i, (t, fn) in enumerate(buttons):
            b = QPushButton(t)
            b.clicked.connect(fn)
            grid.addWidget(b, i // 6, i % 6)
        lay.addLayout(grid)
        self.status = QLabel("")
        self.status.setStyleSheet("color:#9aa3b8")
        lay.addWidget(self.status)

        split = QSplitter()
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search projects…")
        self.search.textChanged.connect(self.fill)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(lambda *_: self.select())
        lv.addWidget(self.search)
        lv.addWidget(self.list, 1)
        split.addWidget(left)

        self.tabs = QTabWidget()
        split.addWidget(self.tabs)
        split.setSizes([330, 920])
        lay.addWidget(split, 1)

        # overview
        ov = QWidget()
        fo = QFormLayout(ov)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.RichText)
        self.m_client = QLineEdit()
        self.m_domain = QLineEdit()
        self.m_status = QComboBox()
        self.m_status.addItems(STATUSES)
        self.m_hosting = QLineEdit()
        self.m_hosting.setPlaceholderText("e.g. cPanel at Hostinger, renews 2027-03")
        self.m_notes = QPlainTextEdit()
        save = QPushButton("💾 Save project details")
        save.clicked.connect(self.save_meta)
        fo.addRow(self.info)
        for lab, w in (("Client", self.m_client), ("Domain", self.m_domain), ("Status", self.m_status),
                       ("Hosting", self.m_hosting), ("Notes / to-do", self.m_notes)):
            fo.addRow(lab, w)
        fo.addRow(save)
        self.tabs.addTab(ov, "📋 Overview")

        # pages & services
        pg = QWidget()
        pv = QVBoxLayout(pg)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Page / section / item", "Type", "Details"])
        self.tree.setColumnWidth(0, 340)
        self.tree.setColumnWidth(1, 120)
        self.tree.itemDoubleClicked.connect(self.open_tree_item)
        pv.addWidget(QLabel("Double-click a page to open it. Change texts in the Visual editor, or press AI change."))
        pv.addWidget(self.tree, 1)
        r = QHBoxLayout()
        rm = QPushButton("🗑 Remove selected service")
        rm.clicked.connect(self.remove_service)
        r.addWidget(rm)
        r.addStretch(1)
        pv.addLayout(r)
        self.tabs.addTab(pg, "🧱 Pages && services")

        # versions
        vs = QWidget()
        vv = QVBoxLayout(vs)
        self.vers = QListWidget()
        vv.addWidget(QLabel("Every AI change / edit saves a version first. Pick one and press Restore."))
        vv.addWidget(self.vers, 1)
        r = QHBoxLayout()
        for t, fn in (("💾 Save version now", self.save_version), ("↩ Restore selected version", self.restore)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            r.addWidget(b)
        r.addStretch(1)
        vv.addLayout(r)
        self.tabs.addTab(vs, "🕘 Versions")

        # publish
        pb = QWidget()
        pbl = QVBoxLayout(pb)
        self.pub = QLabel("")
        self.pub.setWordWrap(True)
        self.pub.setTextFormat(Qt.RichText)
        pbl.addWidget(self.pub)
        r = QHBoxLayout()
        for t, fn in (("🧪 Test on this PC (with software)", self.test), ("⏹ Stop test", self.stop_test),
                      ("📦 Make hosting zip", self.hosting), ("🌍 Open live domain", self.open_domain)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            r.addWidget(b)
        r.addStretch(1)
        pbl.addLayout(r)
        pbl.addStretch(1)
        self.tabs.addTab(pb, "🚀 Publish")

        self.fill()

    # ----------------------------------------------------------------- helpers
    def say(self, t):
        self.status.setText(t)

    def run(self, label, fn, done=None):
        self.say("⏳ " + label + " …")

        def fin(r):
            if isinstance(r, Exception):
                self.say(f"⚠ {label}: {r}")
                QMessageBox.warning(self, "Website Projects", f"{label} failed:\n{r}")
            else:
                self.say(f"✓ {label}" + (f" - {str(r)[:220]}" if isinstance(r, str) else ""))
            self.fill(keep=True)
            if done and not isinstance(r, Exception):
                done(r)
        _Bg(fn, fin)

    def need(self):
        if not self.cur:
            QMessageBox.information(self, "Website Projects", "Choose a website project on the left first.")
            return None
        return self.cur

    # ----------------------------------------------------------------- list / select
    def fill(self, *_, keep=False):
        name = self.cur["name"] if (keep and self.cur) else None
        q = self.search.text().strip().lower()
        self.list.blockSignals(True)
        self.list.clear()
        self.projects = list_projects()
        for p in self.projects:
            brand = p["spec"].get("brand", p["name"])
            st = p["meta"].get("status", "Design")
            if q and q not in (p["name"] + brand + p["meta"].get("client", "")).lower():
                continue
            soft = "🧩 " if p["spec"].get("apps") else ""
            it = QListWidgetItem(f"{soft}{brand}\n   {st} · {dt.datetime.fromtimestamp(p['mtime']):%d %b %H:%M}")
            it.setData(Qt.UserRole, p["name"])
            self.list.addItem(it)
            if p["name"] == name:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        if self.list.count() and not self.list.currentItem():
            self.list.setCurrentRow(0)
        self.select()

    def select(self):
        it = self.list.currentItem()
        if not it:
            self.cur = None
            return
        name = it.data(Qt.UserRole)
        p = next((x for x in self.projects if x["name"] == name), None)
        if not p:
            return
        self.cur = p
        spec, meta = p["spec"], p["meta"]
        pages = [x for x in spec.get("pages") or [] if not x.get("_gen")]
        items = self._catalog_items(spec)
        mods = (spec.get("apps") or {}).get("modules") or []
        self.info.setText(f"<h2>{spec.get('brand', name)}</h2><p>{spec.get('tagline', '')}</p>"
                          f"<p><b>Folder:</b> {p['folder']}<br><b>Pages:</b> {len(pages)} · <b>Services/products:</b> {len(items)} · "
                          f"<b>Style:</b> {spec.get('style', '-')}<br><b>Software:</b> {', '.join(mods) or 'none (static website)'}</p>")
        self.m_client.setText(meta.get("client", ""))
        self.m_domain.setText(meta.get("domain", ""))
        self.m_status.setCurrentText(meta.get("status", "Design"))
        self.m_hosting.setText(meta.get("hosting", ""))
        self.m_notes.setPlainText(meta.get("notes", ""))
        # tree
        self.tree.clear()
        for pgi in pages:
            n = QTreeWidgetItem([pgi.get("title") or pgi.get("slug"), "page", (pgi.get("slug") or "index") + ".html"])
            n.setData(0, Qt.UserRole, ("page", pgi.get("slug")))
            for s in pgi.get("sections") or []:
                sn = QTreeWidgetItem([str(s.get("title") or s.get("type")), s.get("type", ""), str(len(s.get("items") or s.get("slides") or [])) + " items" if (s.get("items") or s.get("slides")) else ""])
                if s.get("type") == "catalog":
                    for it2 in s.get("items") or []:
                        c = QTreeWidgetItem([it2.get("title", ""), "service", it2.get("category", "")])
                        c.setData(0, Qt.UserRole, ("service", it2.get("slug") or it2.get("title")))
                        sn.addChild(c)
                n.addChild(sn)
            self.tree.addTopLevelItem(n)
        self.tree.expandToDepth(0)
        # versions
        self.vers.clear()
        hd = os.path.join(p["folder"], ".history")
        if os.path.isdir(hd):
            for f in sorted((x for x in os.listdir(hd) if x.endswith(".json")), reverse=True)[:60]:
                note = ""
                try:
                    note = open(os.path.join(hd, f + ".note"), encoding="utf-8").read()
                except Exception:
                    pass
                t = dt.datetime.strptime(f[:15], "%Y%m%d-%H%M%S").strftime("%d %b %Y %H:%M:%S")
                vi = QListWidgetItem(f"{t}   {note}")
                vi.setData(Qt.UserRole, f)
                self.vers.addItem(vi)
        lf = p["folder"].rstrip("\\/") + ".ADMIN-LOGIN.txt"
        admin = open(lf, encoding="utf-8").read().replace("\n", "<br>") if os.path.exists(lf) else ""
        self.pub.setText(f"<p><b>Domain:</b> {meta.get('domain') or '-'} · <b>Status:</b> {meta.get('status', 'Design')}</p>"
                         + (f"<p><b>Admin panel login</b><br>{admin}</p>" if admin else "<p>Static website: upload the zip to any hosting "
                                                                                       "(or Netlify Drop).</p>"))

    def _catalog_items(self, spec):
        out = []
        for pg in spec.get("pages") or []:
            if pg.get("_gen"):
                continue
            for s in pg.get("sections") or []:
                if s.get("type") == "catalog":
                    for it in s.get("items") or []:
                        if not any(it is x or (it.get("title") == x.get("title")) for x in out):
                            out.append(it)
        return out

    def save_meta(self):
        p = self.need()
        if not p:
            return
        m = p["meta"]
        m.update(client=self.m_client.text().strip(), domain=self.m_domain.text().strip(), status=self.m_status.currentText(),
                 hosting=self.m_hosting.text().strip(), notes=self.m_notes.toPlainText().strip(), updated=time.time())
        _save_meta(p["folder"], m)
        self.say("✓ project details saved")
        self.fill(keep=True)

    # ----------------------------------------------------------------- actions
    def new_site(self):
        d = NewSiteDialog(self)
        if d.exec() != QDialog.Accepted:
            return
        v = d.values()
        if not v["brief"]:
            return
        W = _W()

        def work():
            return W.make_website(v["brief"], name=v["name"], style=v["style"], multipage=v["kind"] != "landing",
                                  images=v["images"], reference_url=v["reference_url"], kind=v["kind"], software=v["software"])

        def done(r):
            m = re.search(r"Website built: (.+?)\\index\.html", str(r))
            if m:
                _save_meta(m.group(1), {"status": "Design", "created": time.time(), "brief": v["brief"]})
            QMessageBox.information(self, "New website", str(r)[:1500])
        self.run("Building the website (AI writes the content, 1-3 minutes)", work, done)

    def preview(self):
        p = self.need()
        if not p:
            return
        if os.path.exists(os.path.join(p["folder"], "api.php")):
            return self.test()
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.join(p["folder"], "index.html")))

    def visual(self):
        p = self.need()
        if not p:
            return
        from tools import site_editor
        self.run("Opening the visual editor in the browser", lambda: site_editor.open_site_editor(p["name"]))

    def ai_change(self, text=""):
        p = self.need()
        if not p:
            return
        t, ok = QInputDialog.getMultiLineText(self, "AI change", "What should change? (e.g. 'make the slider titles shorter', "
                                              "'add a page about our printing machines', 'translate everything to Arabic', "
                                              "'red and white colours like a printing company')", text or "")
        if not ok or not t.strip():
            return
        snapshot(p["folder"], "before AI change: " + t.strip()[:80])
        W = _W()
        self.run("AI is changing the website", lambda: W.edit_website(p["name"], t.strip()))

    def add_page(self):
        self.ai_change("Add a new page called '...' to the menu with these sections: ...")

    def add_service(self):
        p = self.need()
        if not p:
            return
        spec = p["spec"]
        cats = []
        for it in self._catalog_items(spec):
            if it.get("category") and it["category"] not in cats:
                cats.append(it["category"])
        d = ServiceDialog(self, cats)
        if d.exec() != QDialog.Accepted:
            return
        it = d.item()
        if not it["title"]:
            return
        use_ai = d.ai.isChecked()
        folder = p["folder"]

        def work():
            snapshot(folder, "before adding service: " + it["title"])
            sp = _load_spec(folder)
            if use_ai:
                W = _W()
                try:
                    j = W._ask("You write website text for a service / product detail page. Return ONLY JSON: "
                               '{"short":"one line","description":["paragraph","paragraph"],"features":["",""],"faq":[{"q":"","a":""}]}. '
                               "Never invent prices, numbers, awards or certifications.",
                               f"Business: {sp.get('brand')} - {sp.get('description', '')}\nService: {it['title']} ({it.get('category', '')})")
                    for k in ("short", "description", "features", "faq"):
                        if j.get(k) and not it.get(k):
                            it[k] = j[k]
                except Exception:
                    pass
            targets = [s for pg in sp.get("pages") or [] if not pg.get("_gen") for s in pg.get("sections") or [] if s.get("type") == "catalog"]
            if not targets:
                pages = sp.setdefault("pages", [])
                svc = next((x for x in pages if x.get("slug") == "services"), None)
                if not svc:
                    svc = {"slug": "services", "title": "Services", "sections": [{"type": "pagehead", "crumb": "Services", "title": "Our services"}]}
                    pages.append(svc)
                cat = {"type": "catalog", "title": "", "items": []}
                svc["sections"].append(cat)
                targets = [cat]
            for s in targets:
                if not s.get("limit") or len(s.get("items") or []) < int(s.get("limit") or 0):
                    s.setdefault("items", []).append(dict(it))
            if not any(it["title"] == x.get("title") for s in targets for x in s.get("items") or []):
                targets[0].setdefault("items", []).append(dict(it))
            rebuild(folder, sp)
            return f"'{it['title']}' added with its own page service-{_W().PRO.slug(it['title'])}.html"
        self.run("Adding the service", work)

    def remove_service(self):
        p = self.need()
        it = self.tree.currentItem()
        if not p or not it or not it.data(0, Qt.UserRole) or it.data(0, Qt.UserRole)[0] != "service":
            QMessageBox.information(self, "Remove", "Select a service (under a catalogue) in the list first.")
            return
        key = it.data(0, Qt.UserRole)[1]
        if QMessageBox.question(self, "Remove", f"Remove '{it.text(0)}' from the website? (a version is saved first)") != QMessageBox.Yes:
            return
        folder = p["folder"]

        def work():
            snapshot(folder, "before removing service: " + it.text(0))
            sp = _load_spec(folder)
            for pg in sp.get("pages") or []:
                for s in pg.get("sections") or []:
                    if s.get("type") == "catalog":
                        s["items"] = [x for x in s.get("items") or [] if (x.get("slug") or x.get("title")) != key]
            rebuild(folder, sp)
            return "removed"
        self.run("Removing the service", work)

    def software(self):
        p = self.need()
        if not p:
            return
        have = set((p["spec"].get("apps") or {}).get("modules") or [])
        d = QDialog(self)
        d.setWindowTitle("🧩 Software inside the website")
        v = QVBoxLayout(d)
        v.addWidget(QLabel("Tick the working parts this website needs (an admin panel comes with them):"))
        boxes = []
        for k, lab in SOFT:
            c = QCheckBox(lab)
            c.setChecked(k in have)
            c.key = k
            v.addWidget(c)
            boxes.append(c)
        mail = QLineEdit((p["spec"].get("apps") or {}).get("notify_email", ""))
        mail.setPlaceholderText("e-mail that receives orders / bookings / requests")
        cur = QLineEdit((p["spec"].get("apps") or {}).get("currency", "AED"))
        f = QFormLayout()
        f.addRow("Notify e-mail", mail)
        f.addRow("Currency", cur)
        v.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        v.addWidget(bb)
        if d.exec() != QDialog.Accepted:
            return
        feats = ", ".join(c.key for c in boxes if c.isChecked()) or "contact"
        snapshot(p["folder"], "before software change")
        from tools import web_apps
        self.run("Adding software", lambda: web_apps.add_website_software(p["name"], feats, mail.text().strip(), cur.text().strip() or "AED"),
                 lambda r: QMessageBox.information(self, "Software", str(r)[:1500]))

    def pictures(self):
        p = self.need()
        if not p:
            return
        if QMessageBox.question(self, "AI pictures", "Make AI pictures for the slider, tiles and services that have no picture yet?\n"
                                "(local picture model, about 10 s per picture; replace them with real photos later)") != QMessageBox.Yes:
            return
        folder = p["folder"]

        def work():
            W = _W()
            snapshot(folder, "before AI pictures")
            sp = _load_spec(folder)
            msg = W.PRO.make_images(folder, W.PRO.expand(sp), limit=20)
            rebuild(folder, sp)
            return msg
        self.run("Making pictures", work)

    def hosting(self):
        p = self.need()
        if not p:
            return
        from tools import web_apps

        def done(r):
            QMessageBox.information(self, "Hosting zip", str(r))
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(p["folder"])))
        self.run("Making the hosting zip", lambda: web_apps.website_hosting_package(p["name"]), done)

    def test(self):
        p = self.need()
        if not p:
            return
        from tools import web_apps
        if not os.path.exists(os.path.join(p["folder"], "api.php")):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.join(p["folder"], "index.html")))
            return
        self.run("Starting the test server", lambda: web_apps.test_website(p["name"]))

    def stop_test(self):
        from tools import web_apps
        self.say(web_apps.stop_website_test())

    def open_domain(self):
        p = self.need()
        if p and p["meta"].get("domain"):
            d = p["meta"]["domain"]
            QDesktopServices.openUrl(QUrl(d if d.startswith("http") else "https://" + d))

    def open_folder(self):
        p = self.need()
        if p:
            QDesktopServices.openUrl(QUrl.fromLocalFile(p["folder"]))

    def open_tree_item(self, it, _col):
        p = self.cur
        d = it.data(0, Qt.UserRole)
        if not p or not d:
            return
        if d[0] == "page":
            f = "index.html" if d[1] in (None, "", "index") else d[1] + ".html"
        else:
            f = "service-" + _W().PRO.slug(d[1]) + ".html"
        path = os.path.join(p["folder"], f)
        if os.path.exists(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def duplicate(self):
        p = self.need()
        if not p:
            return
        name, ok = QInputDialog.getText(self, "Duplicate", "Name of the copy (for a new customer / a second design):", text=p["name"] + "-copy")
        name = re.sub(r"[^a-z0-9-]+", "-", (name or "").lower()).strip("-")
        if not ok or not name:
            return
        dst = _folder(name)
        if os.path.exists(dst):
            QMessageBox.warning(self, "Duplicate", "A project with this name exists.")
            return
        shutil.copytree(p["folder"], dst, ignore=shutil.ignore_patterns("data_*", ".history", "config.php", "*.log"))
        _save_meta(dst, {"status": "Design", "created": time.time(), "copied_from": p["name"]})
        self.say(f"✓ copied to {name} (software login is new for the copy)")
        self.fill()

    def use_chat(self):
        p = self.need()
        if not p or not self.main:
            return
        try:
            self.main.input.setPlainText(f"On my website project '{p['name']}' ({p['spec'].get('brand', '')}): ")
            self.main.input.setFocus()
            self.main.raise_()
            self.main.activateWindow()
        except Exception:
            pass

    def save_version(self):
        p = self.need()
        if p:
            note, ok = QInputDialog.getText(self, "Save version", "Note (optional):")
            snapshot(p["folder"], note if ok else "")
            self.fill(keep=True)

    def restore(self):
        p = self.need()
        it = self.vers.currentItem()
        if not p or not it:
            return
        if QMessageBox.question(self, "Restore", f"Go back to the version of {it.text().split('   ')[0]}?\n(the current state is saved as a "
                                "version first)") != QMessageBox.Yes:
            return
        f = os.path.join(p["folder"], ".history", it.data(Qt.UserRole))

        def work():
            snapshot(p["folder"], "before restore")
            with open(f, encoding="utf-8") as fh:
                sp = json.load(fh)
            rebuild(p["folder"], sp)
            return "restored"
        self.run("Restoring", work)
