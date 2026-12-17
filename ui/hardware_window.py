"""🖥 Hardware monitor - live CPU / RAM / Arc GPU / NPU usage."""
import threading

from PySide6.QtCore import Qt, QObject, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton)


def _bar(color):
    b = QProgressBar()
    b.setRange(0, 100)
    b.setTextVisible(True)
    b.setFixedHeight(26)
    b.setStyleSheet(f"QProgressBar{{border:1px solid #2c3346;border-radius:7px;background:#11151d;"
                    f"color:#fff;font-weight:bold;text-align:center;}}"
                    f"QProgressBar::chunk{{background:{color};border-radius:6px;}}")
    return b


class _Sig(QObject):
    data = Signal(dict)


class HardwareWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SuperAI - Hardware monitor")
        self.resize(520, 420)
        try:
            from ui.main_window import STYLE
            self.setStyleSheet(STYLE)
        except Exception:
            pass
        self.sig = _Sig(); self.sig.data.connect(self._paint)
        self._busy = False

        v = QVBoxLayout(self)
        head = QLabel("🖥  Live hardware usage")
        f = QFont(); f.setPointSize(13); f.setBold(True); head.setFont(f)
        v.addWidget(head)

        self.cpu = _bar("#4aa3ff"); self.ram = _bar("#9b7bff")
        self.gpu = _bar("#2fcf7a"); self.npu = _bar("#ffb02e")
        for label, bar in (("CPU", self.cpu), ("RAM", self.ram),
                           ("GPU 1 — Intel Arc 140T", self.gpu), ("NPU 0 — Intel AI engine", self.npu)):
            row = QHBoxLayout()
            lab = QLabel(label); lab.setFixedWidth(190)
            row.addWidget(lab); row.addWidget(bar, 1)
            v.addLayout(row)

        self.detail = QLabel(""); self.detail.setStyleSheet("color:#8a8f98;"); self.detail.setWordWrap(True)
        v.addWidget(self.detail)

        note = QLabel("Note: SuperAI's local models run on the GPU or CPU (via Ollama) — never on the NPU. "
                      "This screen only shows how busy each part is.")
        note.setWordWrap(True); note.setStyleSheet("color:#6b7280;font-size:11px;")
        v.addWidget(note)
        v.addStretch(1)

        row2 = QHBoxLayout()
        self.pause_btn = QPushButton("⏸ Pause"); self.pause_btn.clicked.connect(self._toggle)
        row2.addStretch(1); row2.addWidget(self.pause_btn)
        v.addLayout(row2)

        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.start(1000)
        self._tick()

    def _tick(self):
        if self._busy:
            return
        self._busy = True

        def work():
            try:
                from tools import hardware
                s = hardware.snapshot()
            except Exception as e:
                s = {"error": str(e)}
            self.sig.data.emit(s)

        threading.Thread(target=work, daemon=True).start()

    def _paint(self, s):
        self._busy = False
        if "error" in s:
            self.detail.setText(f"Error reading hardware: {s['error']}")
            return
        self.cpu.setValue(int(s.get("cpu") or 0))
        self.cpu.setFormat(f"{s.get('cpu') or 0:.0f}%")
        self.ram.setValue(int(s.get("ram") or 0))
        self.ram.setFormat(f"{s.get('ram') or 0:.0f}%  ({s.get('ram_used_gb','?')}/{s.get('ram_total_gb','?')} GB)")

        if s.get("gpu") is not None:
            self.gpu.setValue(int(s["gpu"])); self.gpu.setFormat(f"{s['gpu']:.0f}%")
        else:
            self.gpu.setValue(0); self.gpu.setFormat("not reported")

        if s.get("npu_available"):
            self.npu.setValue(int(s["npu"])); self.npu.setFormat(f"{s['npu']:.0f}%")
        else:
            self.npu.setValue(0); self.npu.setFormat("not reported by Windows")

        bits = []
        if s.get("gpu_mem_mb") is not None:
            bits.append(f"GPU memory in use: {s['gpu_mem_mb']} MB")
        if s.get("npu_name"):
            bits.append(f"NPU counter: {s['npu_name']}")
        bits += s.get("notes", [])
        self.detail.setText("  ·  ".join(bits))

    def _toggle(self):
        if self.timer.isActive():
            self.timer.stop(); self.pause_btn.setText("▶ Resume")
        else:
            self.timer.start(1000); self.pause_btn.setText("⏸ Pause")

    def closeEvent(self, e):
        try:
            self.timer.stop()
        except Exception:
            pass
        super().closeEvent(e)
