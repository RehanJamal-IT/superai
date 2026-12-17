"""
Shared IT desk (Google Drive) - the questions shown to the user:
  * IT desk found on Drive, this computer not connected  ->  "Use old data"  /  "Start new"  /  "Later"
  * IT desk on Drive was started new on another computer ->  "Join the new IT desk"  /  "Later"
plus the "Shared IT desk" box for IT window > Connections.
"""
import datetime as dt
import threading

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QGroupBox, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QMessageBox, QCheckBox,
                               QInputDialog)

_keep = []          # keep poll timers alive


def _bg(fn, done):
    """fn() in a thread, done(result_or_exception) on the UI thread."""
    box = {}

    def work():
        try:
            box["r"] = fn()
        except Exception as e:
            box["r"] = e
    threading.Thread(target=work, daemon=True).start()
    t = QTimer()
    _keep.append(t)

    def check():
        if "r" in box:
            t.stop()
            if t in _keep:
                _keep.remove(t)
            done(box["r"])
    t.timeout.connect(check)
    t.start(300)


def _when(ms):
    try:
        return dt.datetime.fromtimestamp(ms / 1000).strftime("%d %b %Y %H:%M")
    except Exception:
        return "?"


_asking = {"on": False}


def ask_workspace(parent, quiet=True, after=None):
    """Check Google Drive and ask the user what to do when needed. quiet=True: say nothing if all is fine."""
    from tools import itdesk_sync as S
    if _asking["on"]:
        return
    if not S.signed_in():
        if not quiet:
            QMessageBox.information(parent, "Shared IT desk", "Sign in to Google first (IT desk > 🔗 Connections > "
                                                              "Sign in to Google).")
        return
    _asking["on"] = True

    def done(info):
        _asking["on"] = False
        if isinstance(info, Exception):
            if not quiet:
                QMessageBox.warning(parent, "Shared IT desk", f"Google Drive: {info}")
            return
        st = info.get("state")
        if st == "created":
            S.start()
            if not quiet:
                QMessageBox.information(parent, "Shared IT desk",
                                        "A shared IT desk was created on your Google Drive with this computer's data "
                                        f"({S.describe(info.get('local', {}))}).\n\nYour Mac / other computers will "
                                        "find it when you sign in to Google there.")
        elif st == "ok":
            S.start()
            if not quiet:
                QMessageBox.information(parent, "Shared IT desk", "This computer is connected to the shared IT desk ✓\n\n"
                                        + ", ".join(c for c in info.get("computers", []) if c))
        elif st == "choose":
            _choose(parent, info, after)
        elif st == "reset":
            _reset(parent, info, after)
        if after and st in ("created", "ok"):
            after()
    _bg(S.check, done)


def _remote_text(info):
    from tools import itdesk_sync as S
    ws = info.get("remote") or {}
    return (f"IT desk on your Google Drive:  {ws.get('name', 'IT Desk')}\n"
            f"Records: {S.describe(info.get('remote_counts', {}))}\n"
            f"Last change: {_when(info.get('remote_updated'))} on {info.get('remote_updated_by') or '?'}\n"
            f"Created on: {ws.get('created_by', '?')}  {_when(ws.get('created'))}")


def _choose(parent, info, after):
    from tools import itdesk_sync as S
    local = info.get("local", {})
    box = QMessageBox(parent)
    box.setWindowTitle("Shared IT desk - Google Drive")
    box.setIcon(QMessageBox.Question)
    box.setText("SuperAI found your IT desk data on Google Drive.\n\n" + _remote_text(info) +
                (f"\n\nThis computer already has: {S.describe(local)}" if local else "") +
                "\n\nWhat do you want to do?")
    use = box.addButton("📂 Use old data", QMessageBox.AcceptRole)
    new = box.addButton("🆕 Start new IT desk", QMessageBox.DestructiveRole)
    box.addButton("Later", QMessageBox.RejectRole)
    box.setInformativeText("Use old data = download it here (this computer's own records are added, no duplicates).\n"
                           "Start new = old data is saved as Excel in Google Drive > SuperAI IT Desk > Archive, "
                           "then a new empty IT desk is made for work.")
    box.exec()
    if box.clickedButton() == use:
        _do(parent, S.join_existing, "Downloading the IT desk from Google Drive …", after)
    elif box.clickedButton() == new:
        _start_new(parent, after)


def _reset(parent, info, after):
    from tools import itdesk_sync as S
    ws = info.get("remote") or {}
    if QMessageBox.question(parent, "Shared IT desk - started new",
                            f"The IT desk on Google Drive was started NEW on {ws.get('created_by', '?')} "
                            f"({_when(ws.get('created'))}).\n\nJoin the new IT desk?\n\nThis computer's old IT data is "
                            f"first saved as Excel in Google Drive > SuperAI IT Desk > Archive and in "
                            f"data\\before_new_itdesk_…  (nothing is lost).") == QMessageBox.Yes:
        _do(parent, S.join_existing, "Joining the new IT desk …", after)


def _start_new(parent, after=None):
    from tools import itdesk_sync as S
    name, ok = QInputDialog.getText(parent, "Start new IT desk", "Name of the new IT desk:",
                                    text=f"METAC IT Desk {dt.date.today():%Y}")
    if not ok:
        return
    if QMessageBox.question(parent, "Start new IT desk",
                            "1) All old IT desk data (Google Drive + this computer) is saved as Excel in\n"
                            "    Google Drive > SuperAI IT Desk > Archive\n"
                            "2) A new, EMPTY IT desk is made for work - on every computer.\n\nContinue?") != QMessageBox.Yes:
        return

    def run():
        ws, saved = S.start_new(name.strip() or None)
        return ws, saved

    def done(r):
        if isinstance(r, Exception):
            QMessageBox.warning(parent, "Start new IT desk", str(r))
            return
        ws, saved = r
        S.start()
        QMessageBox.information(parent, "Start new IT desk",
                                f"New IT desk \"{ws['name']}\" is ready ✓\n\nOld data saved in Google Drive > "
                                f"SuperAI IT Desk > Archive:\n  " + ("\n  ".join(saved) or "(there was no old data)") +
                                "\n\nYour other computers will ask to join it.")
        if after:
            after()
    _bg(run, done)


def _do(parent, fn, busy_text, after):
    from tools import itdesk_sync as S
    S.state["text"] = busy_text

    def done(r):
        if isinstance(r, Exception):
            QMessageBox.warning(parent, "Shared IT desk", str(r))
            return
        S.start()
        QMessageBox.information(parent, "Shared IT desk", f"Done ✓\n\n{r}\n\nOpen the IT desk tabs again to see the data.")
        if after:
            after()
    _bg(fn, done)


class SharedDeskBox(QGroupBox):
    """IT window > Connections: status + buttons."""

    def __init__(self, after_change=None):
        super().__init__("🔁 Shared IT desk - same data on Windows, Mac and new computers (Google Drive)")
        from core.config import config
        from tools import itdesk_sync as S
        self.after = after_change
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Tickets, inventory, licences, staff, contracts, company profiles, checklists, network and "
                           "remote PCs are synced every minute through Google Drive > \"SuperAI IT Desk\". Each computer "
                           "writes only its own file, so nothing is overwritten. Uses the Google sign-in above."))
        self.auto = QCheckBox("Sync automatically")
        self.auto.setChecked(config.get("itdesk_sync", True))
        self.auto.toggled.connect(lambda on: config.set("itdesk_sync", on))
        v.addWidget(self.auto)
        r = QHBoxLayout()
        b1 = QPushButton("🔄 Sync now")
        b1.clicked.connect(self.sync)
        b2 = QPushButton("🔍 Check / choose data…")
        b2.clicked.connect(lambda: ask_workspace(self, quiet=False, after=self.after))
        b3 = QPushButton("🆕 Start new IT desk…")
        b3.clicked.connect(lambda: _start_new(self, self.after))
        b4 = QPushButton("📁 Open in Google Drive")
        b4.clicked.connect(lambda: _bg(S.drive_link, lambda u: QDesktopServices.openUrl(QUrl(u if isinstance(u, str)
                                                                                            else "https://drive.google.com"))))
        for b in (b1, b2, b3, b4):
            r.addWidget(b)
        r.addStretch(1)
        v.addLayout(r)
        self.state = QLabel(S.state["text"] or ("connected" if S.meta_get("workspace") else "not connected yet"))
        self.state.setWordWrap(True)
        v.addWidget(self.state)
        t = QTimer(self)
        t.timeout.connect(lambda: self.state.setText(S.state["text"] or self.state.text()))
        t.start(3000)

    def sync(self):
        from tools import itdesk_sync as S
        if not S.meta_get("workspace") or S.state["need"]:
            ask_workspace(self, quiet=False, after=self.after)
            return
        self.state.setText("syncing with Google Drive …")

        def done(r):
            self.state.setText(f"⚠ {r}" if isinstance(r, Exception) else str(r))
            if S.state["need"]:
                ask_workspace(self, quiet=False, after=self.after)
            elif self.after:
                self.after()
        _bg(lambda: S.sync_now(force=True), done)
