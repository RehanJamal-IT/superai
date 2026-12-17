"""
Remote Support tab for the SuperAI IT desk.

What it does
------------
Keeps a list of your users' computers (name, user, IP / PC name) and lets you
connect to any of them using the remote-help tools that are ALREADY built into
Windows - nothing new to install, nothing listening in the background:

    * Quick Assist        - works on office LAN/VPN and over the internet.
                            You start it, the user clicks "Allow". You see a
                            red bar while you are connected.
    * Remote Desktop      - mstsc, for computers on the office LAN / VPN.
    * Remote Assistance   - msra /offerra, user must accept.

Every connection is written to a small log (data/remote_sessions.db) so each
"Metac Support" session has a record: who, which PC, when, and your note of
what you fixed.

Drop this file in  D:\\SuperAI\\ui\\  and add it to the IT window (2 lines -
see the message from Claude).
"""
import datetime as dt
import os
import socket
import sqlite3
import subprocess
import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QLineEdit, QDialog, QFormLayout, QDialogButtonBox,
                               QTextEdit, QMessageBox, QInputDialog, QSplitter, QTextBrowser)

from ui.market_window import _item, _table, GREEN, RED, GOLD, GREY, TEXT


# --------------------------------------------------------------------- storage
def _db():
    from core.config import DATA_DIR
    con = sqlite3.connect(os.path.join(DATA_DIR, "remote.db"))
    con.execute("""CREATE TABLE IF NOT EXISTS pc(
        id INTEGER PRIMARY KEY, name TEXT, person TEXT, addr TEXT, note TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS session(
        id INTEGER PRIMARY KEY, pc TEXT, person TEXT, addr TEXT,
        method TEXT, started TEXT, note TEXT)""")
    con.commit()
    return con


def pcs():
    con = _db()
    rows = [dict(id=r[0], name=r[1], person=r[2], addr=r[3], note=r[4])
            for r in con.execute("SELECT id,name,person,addr,note FROM pc ORDER BY name")]
    con.close()
    return rows


def save_pc(pc):
    con = _db()
    if pc.get("id"):
        con.execute("UPDATE pc SET name=?,person=?,addr=?,note=? WHERE id=?",
                    (pc["name"], pc["person"], pc["addr"], pc["note"], pc["id"]))
    else:
        con.execute("INSERT INTO pc(name,person,addr,note) VALUES(?,?,?,?)",
                    (pc["name"], pc["person"], pc["addr"], pc["note"]))
    con.commit(); con.close()


def delete_pc(pid):
    con = _db(); con.execute("DELETE FROM pc WHERE id=?", (pid,)); con.commit(); con.close()


def log_session(pc, method, note=""):
    con = _db()
    con.execute("INSERT INTO session(pc,person,addr,method,started,note) VALUES(?,?,?,?,?,?)",
                (pc["name"], pc["person"], pc["addr"], method,
                 dt.datetime.now().strftime("%Y-%m-%d %H:%M"), note))
    con.commit(); con.close()


def sessions(limit=50):
    con = _db()
    rows = con.execute("SELECT pc,person,addr,method,started,note FROM session "
                       "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    con.close()
    return rows


# ------------------------------------------------------------- Windows helpers
def _ping_ok(addr):
    """True if the address answers a single ping (quick LAN reachability check)."""
    if not addr:
        return None
    try:
        r = subprocess.run(["ping", "-n", "1", "-w", "800", addr],
                           capture_output=True, text=True, timeout=4,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "TTL=" in r.stdout.upper()
    except Exception:
        return None


# Microsoft Store product id for Quick Assist (made by Microsoft)
QUICK_ASSIST_STORE_ID = "9P7BP5VNWKX5"


def _run_hidden(args, timeout=15):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def quick_assist_family():
    """Return Quick Assist's PackageFamilyName if the Store app is installed, else None."""
    try:
        r = _run_hidden(["powershell", "-NoProfile", "-Command",
                         "(Get-AppxPackage *QuickAssist*).PackageFamilyName"])
        for line in (r.stdout or "").splitlines():
            if line.strip():
                return line.strip()
    except Exception:
        pass
    return None


def start_quick_assist():
    """Opens Windows Quick Assist. You pick 'Help someone', it shows a code you
    read out to the user; they type it and click Allow.
    Returns (ok, message). message == 'NOT_INSTALLED' means it must be installed."""
    # 1) Windows 11 Store app - launch by its real package family name
    fam = quick_assist_family()
    if fam:
        try:
            subprocess.Popen(["explorer.exe", "shell:AppsFolder\\%s!App" % fam])
            return True, "Quick Assist opened. Choose 'Help someone', then read the code to the user."
        except Exception:
            pass
        try:
            subprocess.Popen(["explorer.exe", "ms-quick-assist:"])
            return True, "Quick Assist opened. Choose 'Help someone', then read the code to the user."
        except Exception:
            pass
    # 2) Windows 10 / older - legacy program, only if it really exists
    legacy = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "quickassist.exe")
    if os.path.exists(legacy):
        try:
            subprocess.Popen([legacy])
            return True, "Quick Assist opened. Choose 'Help someone', then read the code to the user."
        except Exception:
            pass
    return False, "NOT_INSTALLED"


def install_quick_assist():
    """Open the Microsoft Store page for Quick Assist so you can install it (free)."""
    try:
        subprocess.Popen(["explorer.exe",
                          "ms-windows-store://pdp/?ProductId=" + QUICK_ASSIST_STORE_ID])
        return True
    except Exception:
        return False


def start_rdp(addr):
    """Remote Desktop to a PC on the office LAN / VPN."""
    if not addr:
        return False, "Add the computer's name or IP first."
    try:
        subprocess.Popen(["mstsc", "/v:" + addr])
        return True, "Remote Desktop opening to " + addr
    except Exception as e:
        return False, "Could not start Remote Desktop: " + str(e)


def start_msra(addr):
    """Windows Remote Assistance - offer help to a PC on the LAN. User must accept."""
    if not addr:
        return False, "Add the computer's name or IP first."
    try:
        subprocess.Popen(["msra.exe", "/offerra", addr])
        return True, "Remote Assistance offer sent to " + addr + " - the user must click Yes."
    except Exception as e:
        return False, "Could not start Remote Assistance: " + str(e)


# --------------------------------------------------------------------- dialog
class PCDialog(QDialog):
    def __init__(self, parent=None, pc=None):
        super().__init__(parent)
        self.setWindowTitle("Computer")
        self.pc = pc or {}
        f = QFormLayout(self)
        self.name = QLineEdit(self.pc.get("name", ""))
        self.person = QLineEdit(self.pc.get("person", ""))
        self.addr = QLineEdit(self.pc.get("addr", ""))
        self.note = QLineEdit(self.pc.get("note", ""))
        f.addRow("Computer name", self.name)
        f.addRow("User (person)", self.person)
        f.addRow("IP or PC name", self.addr)
        f.addRow("Note", self.note)
        f.addRow(QLabel("IP / PC name is only needed for Remote Desktop and Remote\n"
                        "Assistance. Quick Assist does not need it."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        return dict(id=self.pc.get("id"), name=self.name.text().strip(),
                    person=self.person.text().strip(), addr=self.addr.text().strip(),
                    note=self.note.text().strip())


# ------------------------------------------------------------------------ tab
class RemoteSupportTab(QWidget):
    def __init__(self, run_bg=None):
        super().__init__()
        self.run_bg = run_bg
        v = QVBoxLayout(self)

        row = QHBoxLayout()
        for text, fn in (("➕ Add computer", self.add),
                         ("✏ Edit", self.edit),
                         ("🗑 Remove", self.remove),
                         ("📶 Check online", self.check_online)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

        v.addWidget(QLabel(
            "Select a computer, then choose how to connect. These use the remote-help "
            "tools built into Windows - the user has to allow each session."))

        split = QSplitter(Qt.Vertical)
        self.table = _table(["Computer", "User", "IP / PC name", "Online", "Note"])
        self.table.doubleClicked.connect(self.edit)
        split.addWidget(self.table)

        self.log = QTextBrowser()
        split.addWidget(self.log)
        split.setSizes([460, 240])
        v.addWidget(split, 1)

        crow = QHBoxLayout()
        qa = QPushButton("🖥  Quick Assist  (LAN or internet)")
        qa.setStyleSheet(f"background:{GREEN};color:#06240f;font-weight:bold;padding:7px")
        qa.clicked.connect(self.quick_assist)
        rdp = QPushButton("🔗  Remote Desktop")
        rdp.clicked.connect(self.rdp)
        msra = QPushButton("🙋  Remote Assistance")
        msra.clicked.connect(self.msra)
        for b in (qa, rdp, msra):
            crow.addWidget(b)
        crow.addStretch(1)
        v.addLayout(crow)

        self.refresh()
        self.refresh_log()

    # ---------------------------------------------------------------- helpers
    def _sel(self):
        r = self.table.currentRow()
        if r < 0:
            return None
        it = self.table.item(r, 0)
        return it.data(Qt.UserRole) if it else None

    def refresh(self):
        rows = pcs()
        t = self.table
        t.setRowCount(len(rows))
        for i, x in enumerate(rows):
            t.setItem(i, 0, _item(x["name"] or "(no name)")); t.item(i, 0).setData(Qt.UserRole, x)
            t.setItem(i, 1, _item(x["person"]))
            t.setItem(i, 2, _item(x["addr"]))
            t.setItem(i, 3, _item("", GREY))
            t.setItem(i, 4, _item(x["note"]))

    def refresh_log(self):
        rows = sessions()
        html = ["<b>Recent support sessions</b><br>"]
        if not rows:
            html.append("<span style='color:#8a90a0'>No sessions yet.</span>")
        for pc, person, addr, method, started, note in rows:
            line = f"<span style='color:{GOLD}'>{started}</span> &nbsp; <b>{method}</b> &nbsp; " \
                   f"{pc or ''} {('(' + person + ')') if person else ''} {addr or ''}"
            if note:
                line += f" &nbsp;-&nbsp; {note}"
            html.append(line + "<br>")
        self.log.setHtml("".join(html))

    # ----------------------------------------------------------------- actions
    def add(self):
        d = PCDialog(self)
        if d.exec() == QDialog.Accepted:
            vals = d.values()
            if vals["name"] or vals["addr"]:
                save_pc(vals); self.refresh()

    def edit(self):
        pc = self._sel()
        if not pc:
            return
        d = PCDialog(self, pc)
        if d.exec() == QDialog.Accepted:
            save_pc(d.values()); self.refresh()

    def remove(self):
        pc = self._sel()
        if not pc:
            return
        if QMessageBox.question(self, "Remove", f"Remove {pc['name']}?") == QMessageBox.Yes:
            delete_pc(pc["id"]); self.refresh()

    def check_online(self):
        """Ping every saved PC that has an IP / name (office LAN only)."""
        rows = pcs()
        def work():
            states = {}
            for x in rows:
                states[x["id"]] = _ping_ok(x["addr"]) if x["addr"] else None
            return states
        def done(states):
            for i in range(self.table.rowCount()):
                pc = self.table.item(i, 0).data(Qt.UserRole)
                st = states.get(pc["id"])
                if st is True:
                    self.table.setItem(i, 3, _item("● online", GREEN))
                elif st is False:
                    self.table.setItem(i, 3, _item("● no reply", RED))
                else:
                    self.table.setItem(i, 3, _item("—", GREY))
        if self.run_bg:
            self.run_bg(work, done)
        else:
            done(work())

    def _note_then_log(self, pc, method):
        note, ok = QInputDialog.getText(self, "Session note",
                                        "What is this session for? (saved to the log)")
        log_session(pc, method, note.strip() if ok else "")
        self.refresh_log()

    def quick_assist(self):
        pc = self._sel()
        ok, msg = start_quick_assist()
        if not ok and msg == "NOT_INSTALLED":
            r = QMessageBox.question(
                self, "Quick Assist",
                "Quick Assist is not installed on this computer.\n\n"
                "It is free and made by Microsoft. Open the Microsoft Store to install it now?",
                QMessageBox.Yes | QMessageBox.No)
            if r == QMessageBox.Yes:
                if install_quick_assist():
                    QMessageBox.information(
                        self, "Quick Assist",
                        "Microsoft Store is opening. Click 'Get' / 'Install', then try "
                        "Quick Assist again here.")
                else:
                    QMessageBox.warning(
                        self, "Quick Assist",
                        "Could not open the Store. Open Microsoft Store manually and search "
                        "for 'Quick Assist'.")
            return
        QMessageBox.information(self, "Quick Assist", msg)
        if ok and pc:
            self._note_then_log(pc, "Quick Assist")
        elif ok:
            log_session({"name": "", "person": "", "addr": ""}, "Quick Assist")
            self.refresh_log()

    def rdp(self):
        pc = self._sel()
        if not pc:
            QMessageBox.information(self, "Remote Desktop", "Select a computer first.")
            return
        ok, msg = start_rdp(pc["addr"])
        if not ok:
            QMessageBox.information(self, "Remote Desktop", msg)
            return
        self._note_then_log(pc, "Remote Desktop")

    def msra(self):
        pc = self._sel()
        if not pc:
            QMessageBox.information(self, "Remote Assistance", "Select a computer first.")
            return
        ok, msg = start_msra(pc["addr"])
        QMessageBox.information(self, "Remote Assistance", msg)
        if ok:
            self._note_then_log(pc, "Remote Assistance")
