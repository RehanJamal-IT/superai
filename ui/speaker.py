"""🔊 Read SuperAI's answers aloud with the voices already in Windows (Qt TextToSpeech - offline, nothing to install).

Every answer gets ▶ Play / ⏸ Pause / ⏹ Stop. Urdu text uses an Urdu voice if Windows has one
(Settings > Time & language > Speech > Add voices > Urdu), otherwise the default voice.
"""
import re

from PySide6.QtCore import QObject, Signal, QThread

URDU = re.compile(r"[؀-ۿ]")


def speakable(text):
    """Markdown answer -> clean text for speaking (no code blocks, links, table lines, symbols)."""
    t = text or ""
    t = re.sub(r"```.*?```", " (code block skipped) ", t, flags=re.S)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"https?://\S+", " link ", t)
    t = re.sub(r"(?m)^\s*\|?\s*:?-{3,}.*$", " ", t)          # table separator rows
    t = re.sub(r"(?m)^\s*\|(.*)\|\s*$", lambda m: ", ".join(c.strip() for c in m.group(1).split("|") if c.strip()), t)
    t = t.replace("|", ", ")
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*[-*•]\s+", "", t)
    t = re.sub(r"[*_~>#]", "", t)
    t = re.sub(r"[\U0001F300-\U0001FAFF☀-➿]", " ", t)  # emoji
    t = re.sub(r"\s*\n\s*", ". ", t)
    t = re.sub(r"(\.\s*){2,}", ". ", t)
    return re.sub(r"\s{2,}", " ", t).strip(" .") + "."


class UrduGenThread(QThread):
    """Generate natural Urdu speech (Microsoft Uzma) via edge-tts -> mp3 file. Needs internet."""
    ready = Signal(str)
    failed = Signal()

    def __init__(self, text, voice):
        super().__init__()
        self.text, self.voice = text, voice

    def run(self):
        try:
            import os, tempfile, asyncio, edge_tts
            out = os.path.join(tempfile.gettempdir(), "superai_urdu.mp3")
            async def go():
                com = edge_tts.Communicate(self.text, self.voice)
                await com.save(out)
            asyncio.run(go())
            if os.path.getsize(out) > 200:
                self.ready.emit(out)
            else:
                self.failed.emit()
        except Exception:
            self.failed.emit()


class Speaker(QObject):
    changed = Signal()          # state changed -> chat re-draws its buttons

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tts = None
        self.current = None     # index of the message being read
        self.state = "idle"     # idle / speaking / paused
        self.error = ""
        self._esp = None        # QProcess for eSpeak NG (Urdu, offline)
        self._gen = None        # thread making the online Uzma voice
        self._mp = None         # QMediaPlayer for the mp3
        self._pending = None    # (idx, text) to fall back if online fails

    def _engine(self):
        if self.tts is None:
            from PySide6.QtTextToSpeech import QTextToSpeech
            self.tts = QTextToSpeech(self)
            self.tts.stateChanged.connect(self._on_state)
            try:
                self.tts.setRate(0.05)
            except Exception:
                pass
        return self.tts

    def _on_state(self, st):
        from PySide6.QtTextToSpeech import QTextToSpeech
        if st == QTextToSpeech.State.Speaking:
            self.state = "speaking"
        elif st == QTextToSpeech.State.Paused:
            self.state = "paused"
        elif st in (QTextToSpeech.State.Ready, QTextToSpeech.State.Error):
            if st == QTextToSpeech.State.Error:
                self.error = self.tts.errorString() if hasattr(self.tts, "errorString") else "voice error"
            self.state, self.current = "idle", None
        self.changed.emit()

    def _espeak_path(self):
        import os
        from core.config import config
        from core.config import ROOT
        # 1) the eSpeak NG that comes with SuperAI, 2) a path set in Settings, 3) a normal install
        cand = [os.path.join(ROOT, "espeak", "espeak-ng.exe"), config.get("espeak_path") or ""]
        cand += [os.path.join(os.environ.get("ProgramFiles", r"C:\\Program Files"), "eSpeak NG", "espeak-ng.exe"),
                 os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\\Program Files (x86)"), "eSpeak NG", "espeak-ng.exe"),
                 "espeak-ng.exe"]
        for c in cand:
            if c and (os.path.isfile(c) or c == "espeak-ng.exe"):
                return c
        return ""

    def _speak_urdu_espeak(self, text):
        """Speak Urdu with eSpeak NG (offline). Returns True if it started."""
        exe = self._espeak_path()
        if not exe:
            return False
        try:
            from PySide6.QtCore import QProcess
            from core.config import config
            if self._esp is None:
                self._esp = QProcess(self)
                self._esp.finished.connect(self._esp_done)
            spd = str(int(config.get("voice_urdu_speed", 150)))
            self._esp.start(exe, ["-v", "ur", "-s", spd, text])
            self.state = "speaking"
            self.changed.emit()
            return True
        except Exception:
            return False

    def _esp_done(self, *a):
        self.state, self.current = "idle", None
        self.changed.emit()

    def _pick_voice(self, text):
        """Urdu text -> an installed Urdu voice if there is one; otherwise English."""
        t = self._engine()
        urdu = len(URDU.findall(text)) > len(text) * 0.2
        try:
            from PySide6.QtCore import QLocale
            lang = QLocale.Language.Urdu if urdu else QLocale.Language.English
            loc = next((l for l in t.availableLocales() if l.language() == lang), None)
            if loc is not None and t.locale() != loc:
                t.setLocale(loc)
            self.no_urdu_voice = urdu and loc is None
        except Exception:
            self.no_urdu_voice = False

    def _online(self):
        import socket
        for host, port in (("speech.platform.bing.com", 443), ("8.8.8.8", 53)):
            try:
                socket.create_connection((host, port), timeout=1.5).close()
                return True
            except Exception:
                continue
        return False

    def _edge_available(self):
        try:
            import edge_tts  # noqa: F401
            return True
        except Exception:
            return False

    def _start_online(self, idx, text):
        from core.config import config
        try:
            self._stop_media()
            if self._esp is not None:
                try: self._esp.kill()
                except Exception: pass
            if self.tts:
                self.tts.stop()
            self.current, self.error, self.state = idx, "", "speaking"
            self._pending = (idx, text)
            self.changed.emit()
            self._gen = UrduGenThread(text, config.get("voice_urdu_online") or "ur-PK-UzmaNeural")
            self._gen.ready.connect(self._play_mp3)
            self._gen.failed.connect(self._online_failed)
            self._gen.start()
            return True
        except Exception:
            return False

    def _play_mp3(self, path):
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
            from PySide6.QtCore import QUrl
            if self._mp is None:
                self._mp = QMediaPlayer(self)
                self._ao = QAudioOutput(self)
                self._mp.setAudioOutput(self._ao)
                self._mp.playbackStateChanged.connect(self._mp_state)
            self._mp.setSource(QUrl.fromLocalFile(path))
            self._mp.play()
        except Exception:
            self._online_failed()

    def _mp_state(self, st):
        from PySide6.QtMultimedia import QMediaPlayer
        if st == QMediaPlayer.PlaybackState.StoppedState:
            self.state, self.current = "idle", None
            self.changed.emit()

    def _stop_media(self):
        if self._mp is not None:
            try: self._mp.stop()
            except Exception: pass

    def _online_failed(self):
        # internet voice failed -> fall back to offline eSpeak, then Windows voice
        if not self._pending:
            return
        idx, text = self._pending
        self._pending = None
        if self._espeak_path() and self._speak_urdu_espeak(text):
            self.current = idx
            return
        t = self._engine()
        t.stop()
        self._pick_voice(text)
        self.current, self.state = idx, "speaking"
        t.say(text)
        self.changed.emit()

    def play(self, idx, text):
        clean = speakable(text)
        is_urdu = len(URDU.findall(clean)) > len(clean) * 0.2
        # Urdu: natural online voice (Microsoft Uzma via edge-tts) when internet is up ...
        if is_urdu and self._edge_available() and self._online():
            if self._start_online(idx, clean):
                return
        # ... otherwise the offline eSpeak NG Urdu voice
        if is_urdu and self._espeak_path():
            if self._esp is not None and self.state == "speaking":
                try: self._esp.kill()
                except Exception: pass
            if self.tts:
                self.tts.stop()
            self.current, self.error = idx, ""
            if self._speak_urdu_espeak(clean):
                return
        t = self._engine()
        if self.current == idx and self.state == "paused":
            t.resume()
            return
        t.stop()
        self._pick_voice(clean)
        self.current, self.state, self.error = idx, "speaking", ""
        t.say(clean)
        self.changed.emit()

    def say_lang(self, text, lang="en"):
        """Speak text in a chosen language: 'en', 'ur' (Urdu) or 'de' (German)."""
        from core.config import config
        clean = speakable(text)
        self.stop()
        voices = {"ur": config.get("voice_urdu_online") or "ur-PK-UzmaNeural",
                  "de": config.get("voice_de_online") or "de-DE-KatjaNeural",
                  "en": config.get("voice_en_online") or "en-US-AriaNeural"}
        if self._edge_available() and self._online():
            try:
                self.current, self.state, self.error = 0, "speaking", ""
                self._pending = None
                self.changed.emit()
                self._gen = UrduGenThread(clean, voices.get(lang, voices["en"]))
                self._gen.ready.connect(self._play_mp3)
                self._gen.failed.connect(lambda l=lang, c=clean: self._lang_offline(l, c))
                self._gen.start()
                return
            except Exception:
                pass
        self._lang_offline(lang, clean)

    def _lang_offline(self, lang, clean):
        if lang == "ur" and self._espeak_path() and self._speak_urdu_espeak(clean):
            return
        t = self._engine()
        t.stop()
        try:
            from PySide6.QtCore import QLocale
            langmap = {"en": QLocale.Language.English, "ur": QLocale.Language.Urdu, "de": QLocale.Language.German}
            want = langmap.get(lang, QLocale.Language.English)
            loc = next((l for l in t.availableLocales() if l.language() == want), None)
            if loc is None and lang != "en":
                loc = next((l for l in t.availableLocales() if l.language() == QLocale.Language.English), None)
            if loc is not None:
                t.setLocale(loc)
        except Exception:
            pass
        self.current, self.state, self.error = 0, "speaking", ""
        t.say(clean)
        self.changed.emit()

    def pause(self):
        if self.tts and self.state == "speaking":
            self.tts.pause()

    def stop(self):
        self._pending = None
        self._stop_media()
        if self._esp is not None:
            try: self._esp.kill()
            except Exception: pass
        if self.tts:
            self.tts.stop()
        self.current, self.state = None, "idle"
        self.changed.emit()
