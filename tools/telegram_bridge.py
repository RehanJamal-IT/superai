"""
TELEGRAM = SUPERAI ON YOUR PHONE (two-way).

Write to your own bot from the phone -> the SuperAI on your laptop answers with all its knowledge and tools
(markets, trade plans, helpdesk tickets, jobs, Microsoft 365, memory, web search ...).

Safety
* Only YOUR chat (the chat id saved in Connections) is answered - messages from anyone else are ignored.
* From the phone SuperAI never: controls mouse/keyboard, runs commands, installs, deletes or sends email.
  Anything that would normally show a permission popup on the laptop is refused (nobody is there to approve).
* Works while the laptop is on and SuperAI is open.

Quick commands (instant, no AI thinking): /market  /plan GOLD  /tickets  /digest  /jobs  /help
Anything else = normal chat with SuperAI (it keeps its own phone conversation, /new starts fresh).
"""
import threading
import time

import requests

from core.config import config
from core.permissions import remote
from core.runtime import runtime

HELP = ("🤖 SuperAI on your phone\n"
        "Just write normally (Urdu / English) - e.g. 'gold kab buy karun?', 'any urgent tickets?', "
        "'new jobs in Malta?'.\n\nQuick commands:\n/market - all symbols: verdict, entry, SL, TP\n"
        "/plan GOLD - full trade plan for one symbol\n/tickets - open + overdue helpdesk tickets\n"
        "/digest - my day (calendar, mail, tickets, markets, jobs)\n/jobs - best new job matches\n"
        "/alert GOLD 2700 - price alert\n/new - start a fresh conversation\n\n"
        "From the phone I only read and advise - I never trade, send emails, run commands or control the laptop.")


def _api(method, http_timeout=60, **params):
    token = config.get("telegram_token", "")
    r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=params, timeout=http_timeout)
    return r.json()


def _reply(chat, text):
    text = text or "(no answer)"
    for i in range(0, len(text), 3900):
        try:
            _api("sendMessage", chat_id=chat, text=text[i:i + 3900], disable_web_page_preview="true")
        except Exception:
            pass


class Bridge(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="telegram-bridge")
        self.stop = threading.Event()
        self.agent = None
        self.offset = int(config.get("telegram_offset", 0) or 0)

    # ------------------------------------------------------------ quick commands (no LLM)
    def quick(self, text):
        t = text.strip()
        low = t.lower()
        if low in ("/start", "/help", "help"):
            return HELP
        if low == "/new":
            if self.agent:
                self.agent.reset()
            return "🆕 New phone conversation started. (The old one is saved in History on the laptop.)"
        if low.startswith("/market"):
            from tools import market_pro as P
            lines = [P.market_sessions().split("\n")[0]]
            for k in P.watchlist():
                try:
                    p = P.trade_plan(k)
                    f = lambda x: P.M.fmt(x, p["price"])
                    s = p["setups"][0] if p["setups"] else None
                    icon = {"READY": "🟢", "CAREFUL": "🟡", "WAIT": "⏳", "NO TRADE": "⛔"}[p["verdict"]]
                    lines.append(f"{icon} {p['name']} {f(p['price'])} - {p['verdict']} | outlook "
                                 f"{p['outlook']['direction']} {p['outlook']['confidence']}%"
                                 + (f"\n   {s['order']} {f(s['entry'])} | SL {f(s['sl'])} | TP {f(s['tp1'])} / {f(s['tp2'])}"
                                    if s else ""))
                except Exception as e:
                    lines.append(f"{k}: {e}")
            return "\n".join(lines) + "\n\n(Probabilities, not a promise. Always use the stop-loss.)"
        if low.startswith("/plan"):
            from tools import market_pro as P
            sym = t.split(maxsplit=1)[1] if len(t.split()) > 1 else "GOLD"
            return P.plan_text(P.trade_plan(sym))
        if low.startswith("/alert"):
            from tools import market_pro as P
            parts = t.split()
            if len(parts) < 3:
                return "Use: /alert GOLD 2700"
            aid, cond, price = P.add_alert(parts[1], float(parts[2].replace(",", "")), "auto", "from phone")
            P.start()
            return f"🔔 Alert #{aid}: {parts[1].upper()} {cond} {parts[2]} (now {P.M.fmt(price, price)})."
        if low.startswith("/tickets"):
            from tools import helpdesk as H
            return H.helpdesk_summary() + "\n\n" + H.ticket_list("open")[:3000]
        if low.startswith("/digest"):
            from tools import daily
            return daily.daily_digest()
        if low.startswith("/jobs"):
            from tools import jobs as J
            return J.job_list(65, 7)
        return None

    # ------------------------------------------------------------ AI answer
    def ask(self, text):
        if self.agent is None:
            from core.agent import Agent
            self.agent = Agent(source="phone")
        return self.agent.run("(Message from Rehan's PHONE via Telegram - answer short and clear, plain text, no "
                              "tables; you can only read and advise from the phone.)\n" + text, shown=text)

    def handle(self, chat, text):
        remote.active = True
        try:
            runtime.emit("alert", f"📱 From phone: {text[:200]}")
            try:
                ans = self.quick(text)
            except Exception as e:
                ans = f"⚠ {e}"
            if ans is None:
                _api("sendChatAction", http_timeout=10, chat_id=chat, action="typing")
                try:
                    ans = self.ask(text)
                except Exception as e:
                    ans = f"⚠ SuperAI error: {e}"
            _reply(chat, ans)
            if text.strip().startswith("/") and text.strip().lower() not in ("/start", "/help", "/new"):
                try:    # quick commands also go into History -> Tasks
                    from core import history
                    if self.agent is None:
                        from core.agent import Agent
                        self.agent = Agent(source="phone")
                    if not self.agent.session_id:
                        self.agent.session_id = history.new_session(text, "phone")
                    history.add_message(self.agent.session_id, "user", text)
                    history.add_message(self.agent.session_id, "ai", ans)
                    history.add_task(self.agent.session_id, text, ans, [], 0, "done", "phone")
                except Exception:
                    pass
        finally:
            remote.active = False

    def run(self):
        while not self.stop.is_set():
            if not (config.get("telegram_token") and config.get("telegram_chat_id")) or not config.get("telegram_two_way", True):
                self.stop.wait(30)
                continue
            try:
                j = _api("getUpdates", http_timeout=70, offset=self.offset, timeout=50)
                if not j.get("ok"):
                    self.stop.wait(30)
                    continue
                for u in j.get("result", []):
                    self.offset = u["update_id"] + 1
                    config.set("telegram_offset", self.offset)
                    msg = u.get("message") or {}
                    chat = (msg.get("chat") or {}).get("id")
                    text = msg.get("text") or ""
                    if not chat or not text:
                        continue
                    if str(chat) != str(config.get("telegram_chat_id")):
                        # someone else (e.g. a technician) pressed START: remember the chat so Rehan can link
                        # it to a technician in IT desk > Connections. They get NO access to SuperAI.
                        who = " ".join(x for x in ((msg.get("from") or {}).get("first_name"),
                                                   (msg.get("from") or {}).get("last_name")) if x) or str(chat)
                        pend = config.get("telegram_pending") or {}
                        if str(chat) not in pend:
                            pend[str(chat)] = who
                            config.set("telegram_pending", pend)
                            runtime.emit("alert", f"📱 Telegram: {who} started your bot (chat {chat}). Link him as a "
                                                  f"technician in IT desk > Connections if you want.")
                            try:
                                _reply(chat, "Hello! This is the IT team bot. If you are an IT technician, your "
                                             "manager can now link you - you will receive your tickets here.")
                            except Exception:
                                pass
                        continue
                    self.handle(chat, text)
            except requests.exceptions.RequestException:
                self.stop.wait(15)
            except Exception as e:
                runtime.emit("error", f"telegram bridge: {e}")
                self.stop.wait(15)


bridge = None


def start():
    global bridge
    if bridge is None or not bridge.is_alive():
        bridge = Bridge()
        bridge.start()
    return bridge
