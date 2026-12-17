"""
DAILY AUTOMATION
* daily_digest(): ONE overview each morning - Outlook calendar today, unread important emails, helpdesk (open /
  overdue), markets (sessions, trade-plan verdicts, news to avoid), career (new good jobs, follow-ups).
* Scheduler (runs inside SuperAI): job search once a day, overdue-ticket reminders 09:00 + 14:00, weekly trading
  journal on Saturday 10:00 - also sent to your phone if Telegram is set up.
"""
import datetime as dt
import threading
import time

from core.config import config
from core.runtime import runtime
from tools.registry import tool


def _section(title, fn):
    try:
        body = fn()
        return f"## {title}\n{body}" if body else ""
    except Exception as e:
        return f"## {title}\n(could not read: {str(e)[:160]})"


def outlook_today():
    from core.permissions import permissions
    from tools.office import _outlook
    permissions.require("email_read", "Read today's Outlook calendar")
    ns = _outlook("Read Outlook calendar").GetNamespace("MAPI")
    items = ns.GetDefaultFolder(9).Items
    items.IncludeRecurrences = True
    items.Sort("[Start]")
    today = dt.date.today()
    rng = items.Restrict(f"[Start] >= '{today:%m/%d/%Y} 00:00 AM' AND [Start] < '{today + dt.timedelta(days=1):%m/%d/%Y} 00:00 AM'")
    out = []
    for it in rng:
        try:
            out.append(f"- {it.Start.strftime('%H:%M')}-{it.End.strftime('%H:%M')} {it.Subject}"
                       + (f" ({it.Location})" if it.Location else ""))
        except Exception:
            continue
        if len(out) >= 15:
            break
    return "\n".join(out) or "No meetings today."


def unread_mail():
    import re
    from tools.office import outlook_inbox
    txt = outlook_inbox(days=1, max_results=15, unread_only=True)
    # never copy one-time codes / OTPs into the digest (it can go to the phone)
    return re.sub(r"(?i)((?:code|otp|verification|passcode|pin)[^\n]{0,40}?)\b\d{4,8}\b", r"\1[code hidden]", txt)


def helpdesk_part():
    from tools import helpdesk
    return helpdesk.helpdesk_summary()


def market_part():
    from tools import market_pro as P
    lines = [P.market_sessions()]
    for k in P.watchlist():
        try:
            p = P.trade_plan(k)
            s = p["setups"][0] if p["setups"] else None
            f = lambda x: P.M.fmt(x, p["price"])
            lines.append(f"- {p['name']} {f(p['price'])}: {p['verdict']}, outlook {p['outlook']['direction']} "
                         f"{p['outlook']['confidence']}%" + (f", {s['order']} {f(s['entry'])} SL {f(s['sl'])} TP {f(s['tp1'])}"
                                                            if s else ""))
        except Exception as e:
            lines.append(f"- {k}: {e}")
    return "\n".join(lines)


def career_part():
    from tools import jobs
    good = [j for j in jobs.jobs(70, days=2, limit=8)]
    due = jobs.follow_ups_due()
    out = [f"- {j['score']}% {j['title']} | {j['company']} | {j['location']} [{j['id']}]" for j in good]
    if due:
        out.append("Follow up: " + "; ".join(f"{a['company']} ({a['title']})" for a in due[:5]))
    return "\n".join(out) or "No new strong job matches."


@tool("DAILY DIGEST - everything for his day in one view: today's meetings, unread emails, helpdesk tickets, "
      "markets (trade-plan verdicts, news), new jobs and follow-ups. Use for 'good morning' / 'what's my day'.",
      {"send_to_phone": ("boolean", "also send to his Telegram")})
def daily_digest(send_to_phone=False):
    parts = [f"# Daily digest - {dt.datetime.now():%A %d %B %Y, %H:%M}",
             _section("Calendar today", outlook_today), _section("Unread emails (24 h)", unread_mail),
             _section("Helpdesk", helpdesk_part), _section("Markets", market_part), _section("Career", career_part)]
    txt = "\n\n".join(p for p in parts if p)
    if send_to_phone:
        try:
            from tools import notify
            notify.send(txt, wait=True)
        except Exception:
            pass
    return txt


# ------------------------------------------------------------------ scheduler
class Scheduler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()

    def _once(self, key, hour, minute=0, weekday=None):
        """True once per day (or week) after the given local time."""
        now = dt.datetime.now()
        if weekday is not None and now.weekday() != weekday:
            return False
        if (now.hour, now.minute) < (hour, minute):
            return False
        tag = now.strftime("%Y-%m-%d") + key
        done = config.get("sched_done") or {}
        if done.get(key) == tag:
            return False
        done[key] = tag
        config.set("sched_done", done)
        return True

    def run(self):
        self.stop.wait(90)
        while not self.stop.is_set():
            try:
                if config.get("career_daily", True) and self._once("jobs", 9, 15):
                    from tools import jobs
                    jobs.daily_scan()
                if self._once("licences", 9, 5):
                    try:
                        from tools import inventory
                        inventory.expiry_reminder()
                    except Exception as e:
                        runtime.emit("error", f"licence reminder: {e}")
                for h in (9, 14):
                    if self._once(f"tickets{h}", h, 0):
                        from tools import helpdesk
                        helpdesk.overdue_reminder()
                if self._once("journal", 10, 0, weekday=5):
                    try:
                        from tools import journal
                        journal.weekly_report()
                    except Exception:
                        pass
            except Exception as e:
                runtime.emit("error", f"scheduler: {e}")
            self.stop.wait(300)


scheduler = None


def start():
    global scheduler
    if scheduler is None or not scheduler.is_alive():
        scheduler = Scheduler()
        scheduler.start()
    return scheduler
