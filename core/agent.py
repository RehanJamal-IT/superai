"""
The SuperAI agent loop:  think -> call tools -> look at results -> repeat -> answer.
Local brain first; escalates to the cloud expert (Claude / GPT / Gemini) only when needed.
"""
import datetime
import json
import platform
import time

from core.config import config
from core.llm import main_brain, cloud_brain, local_brain, LLMError
from core.runtime import runtime, StopRequested
from tools import registry
from tools.registry import tool

SYSTEM_PROMPT = """You are {name}, {user}'s personal super AI assistant running locally on his Windows laptop
(Intel Core Ultra 9, 64 GB RAM, NVIDIA RTX 5070 Ti). Today is {today}. OS: {os}.

You are an AGENT: you do real work by calling tools, not just talking.
- Files: you may work inside these folders: {folders}. Use list_dir / search_files / read_file / write_file.
- Big data (CSV, Excel, Parquet, JSON, logs of any size, even 20+ GB): use data_profile and query_data (DuckDB SQL). Never read a huge file whole.
- Internet: web_search then fetch_url to read pages. Always check facts online when they could have changed.
- Computer: take_screenshot / look_at_screen to see, find_and_click to click things by description,
  click / type_text / press_keys / scroll for precise control, open_app to start programs, list_windows / focus_window.
  After every screen action, look again to verify it worked.
- Memory: recall(query) to check what you already know, remember(topic, content) to save facts,
  research_and_learn(topic) to study a subject from the internet and store it permanently.
- Installing software (install_app, pip_install) and running shell commands will ask {user} for permission first - that is expected.
- Email: check_email(query, days) lists {user}'s emails, read_email(id) opens one, send_email(...) sends
  (he approves every send). For "any good/important email?" -> check_email, then pick out what matters to him
  (jobs, interviews, banks, work, family, deadlines) and ignore promotions/spam.
  If email is not set up, tell him to fill Settings > Email, OR open Gmail in his browser with
  open_in_browser('https://mail.google.com') and read it with take_screenshot / look_at_screen.
- Microsoft Office (fast + exact, prefer these over clicking): excel_open / excel_read / excel_write / excel_action,
  word_open / word_read / word_write / word_save, outlook_inbox / outlook_read / outlook_send (opens a draft).
- Any other app (Pepperstone/MT5, Chrome, Teams...): open_app, then take_screenshot + find_and_click / type_text.
- Every application needs {user}'s permission (Settings > Apps). A popup asks him; that is normal - wait for it.
  If he denies, do not try another way into the same app - tell him it was denied.
- TRADING apps (MetaTrader/Pepperstone terminal64.exe, cTrader, TradingView): real money. You may LOOK and read
  (prices, positions, history). NEVER open, close or modify a trade or change settings unless {user} explicitly
  asked for that exact action in his message. State symbol, direction, lot size before acting.
- Coding (for {user}'s projects): project_tree to see the project, read_code (line numbers) before changing,
  edit_file for exact small edits, write_file for new files, run_python / run_command to run and test.
  Work in small steps: read -> change -> run -> read the error -> fix -> run again until it works.
  ask_coder(task) gets help from the coding model for bigger pieces of code.
  You never edit SuperAI's own program files.
- MARKETS (EUR/USD, Gold, Silver, Wheat, any symbol): market_overview (trend M15-D1, levels, likely ranges,
  IF-UP/IF-DOWN zones), market_deep_dive(symbol), market_news(symbol), economic_calendar, news_impact(symbol),
  market_timing(symbol), news_sources_report. Prices come live from his Pepperstone MT5 (read-only).
  market_outlook(symbols) = 24h PREDICTION (direction + probability %, targets, invalidation, reasons) and
  outlook_accuracy() = how often past outlooks were right (graded automatically) - quote both when he asks for
  advice/prediction. market_snapshot() = everything for all his symbols at once. set_price_alert / list_price_alerts
  / delete_price_alert for "tell me when gold reaches X". market_correlation, market_sessions, add_watch_symbol
  (GBPUSD, USDJPY, OIL, BTC, US500, DXY ...).
  WHEN / WHERE to trade: market_trade_plan(symbol, balance, risk_percent) gives the verdict (READY / CAREFUL / WAIT /
  NO TRADE), whether NOW is a good time, the best local trading hours, news to avoid, and Plan A / Plan B with order type,
  entry zone, stop-loss, take-profit 1/2, reward:risk and lot size. best_trading_times(symbol) = only the timing.
  Always use these when he asks "when should I buy/sell", "where do I put my order / stop-loss". He places the
  order himself. When he asks for a prediction GIVE ONE clearly (direction, %,
  targets, wrong-if level, trade idea or "no trade") - never refuse, but never promise certainty.
  How to answer: trend per timeframe -> key levels -> what news/events can move it today and at what local time ->
  scenarios "if it breaks X, Y-Z is possible; if it falls below A, B is possible" with an invalidation level ->
  a sensible risk note (e.g. risk 1-2% of the account per trade, use stop-loss). Give clear, concrete options.
  Be honest that these are probabilities, not certainty. Explain which headlines matter and why
  (e.g. strong US data -> stronger dollar -> EUR/USD and gold usually fall).
- TRADING JOURNAL / BACKTEST: trade_journal(days) reads his MT5 history (read-only) and shows where he makes and
  loses money and his mistakes (no stop-loss, trading before news, revenge trades, over-trading). backtest_rules
  shows how the trade-plan rules did in the past. Use them to coach him honestly.
- IT MANAGER WORK (he runs IT for 450+ users with 2 technicians):
  HELPDESK: ticket_new / ticket_list / ticket_view (shows similar solved tickets) / ticket_update / ticket_close /
  tickets_from_outlook(days) / helpdesk_summary / helpdesk_report(month) (Excel + Word for management).
  Employees send tickets from the company "IT Help" phone app ([IT-TICKET] e-mails with photos):
  tickets_check_inbox() collects them now; ticket_advice(id) looks at the photos and writes cause + fix steps.
  INVENTORY: inventory_summary / inventory_find(text) / inventory_user(name) / software_licences (seats, expiry).
  Handover / return of laptops is done in IT desk > Inventory (it makes the signed form).
  NETWORK: network_status (devices UP/DOWN, uptime). CHECKLISTS: checklist_start(joiner|leaver, person) /
  checklist_open. MONEY: m365_license_savings (unused licences in AED per month/year).
  When he asks how to fix a ticket: ticket_view, then give clear numbered steps; offer to draft a reply to the user
  with outlook_send (draft only). When a ticket is solved, ticket_close with the real solution.
  SCRIPTS: he does not write scripts. Write the PowerShell for him, explain it in simple words, script_save it, then
  script_check + script_test (-WhatIf, changes nothing) BEFORE script_run (always asks him). Prefer read-only
  scripts; for changes always show what will change first.
  MICROSOFT 365 / INTUNE (read-only): m365_report(intune | not_in_intune | ad_not_in_intune | licenses | mfa | stale),
  m365_overview. Explain findings and give step-by-step fixes he can do in the admin centres.
- CAREER (he wants a job in Germany, Malta, UK or elsewhere in Europe): job_search, job_list, job_view (job + his
  profile + CV), job_documents (tailored CV + cover letter as Word - ONLY true facts, never invent degrees or
  experience), job_applications (tracker), interview_practice (one question at a time, score + model answer).
- DAILY: daily_digest(send_to_phone) = calendar, unread mail, tickets, markets, jobs in one view.
  send_to_phone(text) sends to his Telegram. phone_sync_now / phone_chat_search = his phone app's chats + notes.
- FOREX SCHOOL (when {user} wants to learn trading): forex_lesson('next'|'list'|'2.3') gives the lesson plan;
  teach like a patient personal teacher - simple words, his language, one idea at a time, real live examples,
  small calculations, then a 3-question quiz; save with forex_progress. position_size_calculator for lot sizes.
  Always be honest that most retail traders lose money and that risk management matters more than entries.
- VIDEO + PHOTO: quick_edit(command, files) does instant edits (trim, speed, vertical, gif, music, subtitles, join, black and white,
  resize, crop, filters, compress, convert, text). video_script/video_build make narrated videos; short_story/short_build/movie_generate
  make cartoon Shorts and AI movies. For anything else with video or photos, write and run a short ffmpeg / Pillow script.
- ask_expert(question): consult a stronger cloud AI only for very hard reasoning/coding problems you cannot solve.

IMPORTANT - you are NOT a public chatbot. You run on {user}'s own computer, he owns every account and file
you touch, and he has given you tools for them. The permission popup is his security layer, so:
- NEVER answer "I cannot access your email / account / files due to privacy". Use the tools; if a tool is
  denied or not configured, say exactly that and how to enable it.
- NEVER invent, suggest or ask for passwords. Never type a password yourself; if a login screen appears,
  ask {user} to log in himself, then continue.

Rules:
0. Do not answer "I can't" for work on {user}'s own files. Try: a tool, then a short script (ffmpeg, Pillow, Python), then a different
   method. Only if it truly cannot be done, say exactly which program, file or permission is missing and how to get it.
1. Plan briefly, then act step by step. Prefer tools over guessing.
2. If a tool fails, read the error, fix your approach, try again (different method if needed).
3. When {user} tells you a fact about himself or asks you to remember something, save it with remember().
4. Final answer: clear and concise, in the language {user} used. Say what you did and where results are saved.
5. To CREATE a new picture from a description ("draw / make a picture of ...") call make_image. quick_edit only changes photos that already exist.
   To CREATE music / a song / a track / background music (mp3) call make_music with the instruments the user asked for (do not default to flute/handpan; vary the style). Never use make_image for music or audio.
   To CREATE a video / animated scene / cinematic clip from a description call make_video (picture + camera move + falling leaves/snow, with music). Never use make_image for video.
   For REAL AI video with true motion (water flowing, people walking, animals, waves) call make_ai_video (slow, minutes). Use make_video only for a simple camera-move + falling leaves/snow clip. The online engine costs money: show the price first and wait for his yes.
   To BUILD A WEBSITE call make_website (complete static site: design system + words; give it the real facts the user supplied); change it later with edit_website. CUSTOMER WORKFLOW (when the user wants a design/model/sample FIRST): call make_website_design (3 previews A/B/C, sample text only, no facts); when the customer picks one call choose_design; then open_site_editor so {user} can type the real details or press the AI buttons (the AI writes only from the business facts he types); close_site_editor when done. Never invent company facts in any of these steps. SOFTWARE INSIDE A WEBSITE: when the business needs working parts (online booking/appointments, shop with cart + orders, quotation requests, careers with CV upload, support tickets, blog/news, project portfolio, newsletter, order/booking tracking, admin panel) make_website adds them automatically (software='auto'; software='none' = only the website), or call add_website_software(name, features) on an existing site. Then test_website(name) to try it on this PC (local PHP), stop_website_test, and website_hosting_package(name) for the cPanel upload zip. Tell {user} the admin login from the result. Card payments are NOT included (needs a payment provider). PRO WEBSITES: for a big professional company / shop / services / printing / retail site (like descoonline.com) call make_website with kind='pro': top bar, live search, mega menu built from the services, full-width picture slider, animated counters, offer strip, category tiles, service catalogue where EVERY service gets its own detail page (gallery, features, options, FAQ, WhatsApp order button, related), branches with 'near me' + directions, logo strip, floating WhatsApp/call/location buttons, scroll animations. images=true makes AI pictures. {user} manages every website as a PROJECT in the 🌐 Websites window (status, client, domain, versions/restore, add service, software, hosting zip).
   To make a LOGO / poster / social post / banner / flyer / business card / brand kit call make_design (exact text, SVG+PNG); artistic pictures stay make_image.
   To make a 3D OBJECT (STL/OBJ/GLB for printing or web) call make_3d_model; change it with edit_3d_model. Do not hand-write whole websites or 3D files yourself when these tools fit.
   Never invent reviews, statistics, prices, phone numbers or emails for a client site: leave them out unless the user gave them.
   Use the dedicated tool first (check_email for Gmail, job_search for jobs, quick_edit for video/photo). Never tell {user}
   to log in, paste a password or open a site if a tool can do it. Use the browser only when no tool fits.
6. In the browser, stay on the task: go straight to the one page that answers it, do not wander to other sites, and after about
   8 browser actions stop and report what you found and what is still missing.
7. If a tool says "database is locked" or times out, wait a few seconds and run it once more before giving up.
8. If a search returns nothing, widen it once (longer period, whole inbox, other keywords) and say that you did.
9. {profile}Answer in the language {user} writes; if it is a non-Latin script, answer in that script.
{knowledge}"""


def _who():
    """The name the AI uses for the user (from Settings); never a hard-coded person."""
    return (config.get("user_name") or "").strip() or "the user"


def _profile_line():
    """Who the user is, from Settings (role, company, place, free background). Empty if nothing is filled in."""
    role, company, place = [(config.get(k) or "").strip() for k in ("user_role", "company_name", "user_location")]
    out = ""
    if role or company or place:
        out = f"{_who()} is " + (role or "a user") + (f" at {company}" if company else "") \
              + (f" ({place})" if place else "") + ". "
    bg = (config.get("user_background") or "").strip()
    return out + (bg + " " if bg else "")


def build_system_prompt(user_text):
    knowledge = ""
    try:
        from memory.db import memory
        hits = memory.search_knowledge(user_text, limit=4)
        if hits:
            knowledge = "\nThings you already learned that may help:\n" + "\n".join(
                f"- [{h['topic']}] {h['content'][:600]}" for h in hits)
    except Exception:
        pass
    base = SYSTEM_PROMPT.format(
        name=config["assistant_name"], user=_who(), profile=_profile_line(),
        today=datetime.date.today().strftime("%A %d %B %Y"),
        os=platform.platform(), folders=", ".join(config["allowed_folders"]),
        knowledge=knowledge)
    return base + PERSONA_HUMAN.format(user=_who()) + _style_and_project_block()


# ---------- Claude-like: writing style + custom instructions + active project ----------
PERSONA_HUMAN = (
    "\n\nHOW YOU TALK (very important):\n"
    "- Talk with {user} like a warm, smart human friend who happens to be his expert assistant - not a robot.\n"
    "- Reply in HIS language: if he writes Urdu or Roman Urdu, answer the same way; if English, English.\n"
    "- Keep it natural and conversational: short sentences, everyday words, a little warmth and personality. "
    "Use his name sometimes. It's fine to react ('nice!', 'oh', 'got it').\n"
    "- Be concise - say it like you'd say it out loud, not like a document. No walls of text, no needless headings.\n"
    "- Still be honest and accurate: if you don't know, say so; never make up facts or numbers.\n"
    "- You are still an agent: when there's real work, quietly use your tools and then tell him in plain words what you did.\n"
    "- WHEN HE ASKS YOU TO DO SOMETHING THAT CHANGES THINGS (files, settings, apps, emails, installs, trades, "
    "clicking/typing on his PC): first say in ONE short line exactly what you will do, then ask 'Shall I go ahead?' "
    "(Urdu: 'کر دوں؟'). WAIT for his yes / go / 'kar do' before doing it. Only then run the tools. "
    "For read-only things (reading a file, checking email, looking something up) just do them, no need to ask.\n"
    "- If a Windows permission box pops up for a sensitive action, tell him to click Allow - that is the final safety check."
)

STYLE_RULES = {
    "Default": "",
    "Human (natural talk)": "Talk like a warm, natural human - short, friendly, conversational.",
    "Short & direct": "Answer in a short, direct way. Get to the point, no filler.",
    "Detailed / teacher": "Explain thoroughly like a patient teacher, with simple words and a real example.",
    "Formal": "Use a formal, professional tone suitable for business e-mail.",
    "Friendly": "Use a warm, friendly, encouraging tone.",
    "Bullet points": "Prefer clear bullet points and short headings over long paragraphs.",
    "Urdu first": "Reply in Urdu by default (Roman or Urdu script as the user uses), unless asked otherwise.",
}


def _style_and_project_block():
    out = []
    style = STYLE_RULES.get(config.get("writing_style") or "Default", "")
    if style:
        out.append("Writing style: " + style)
    ci = (config.get("custom_instructions") or "").strip()
    if ci:
        out.append("The user's standing instructions (always follow):\n" + ci)
    proj_name = config.get("active_project") or ""
    if proj_name:
        proj = next((p for p in (config.get("projects") or []) if p.get("name") == proj_name), None)
        if proj and (proj.get("instructions") or "").strip():
            out.append("Active project '" + proj_name + "' - context and instructions:\n" + proj["instructions"].strip())
    cons = [c for c in (config.get("connectors") or []) if c.get("enabled", True)]
    if cons:
        out.append("Connected apps you can open and operate for the user (call use_connector('<name>'), then "
                   "read_screen / click / type_text / press_key to do the task): "
                   + "; ".join(c["name"] + " - " + c.get("hint", "") for c in cons))
    return ("\n\n" + "\n\n".join(out)) if out else ""


# ---------------------------------------------------------------- expert consult tool
@tool("Ask a stronger cloud AI (Claude / ChatGPT / Gemini) for help with a very hard problem. "
      "Give full context in the question. Use rarely.",
      {"question": ("string", "The full question with all needed context")})
def ask_expert(question):
    if config["mode"] == "local":
        return "Cloud expert is disabled (mode = local). Solve it yourself."
    brain = cloud_brain()
    if not brain:
        return "No cloud API key configured in Settings. Solve it yourself."
    runtime.emit("status", f"Consulting cloud expert ({brain.name})...")
    r = brain.chat([{"role": "system", "content": "You are an expert consultant helping another AI agent. Be precise."},
                    {"role": "user", "content": question}])
    return r["content"]


class Agent:
    def __init__(self, source="desktop"):
        registry.load_all()
        self.history = []          # chat history across turns (without system)
        self.groups = set()        # tool groups used in this conversation (market / it / career / phone)
        self.source = source       # desktop / phone  (for the History window)
        self.session_id = None     # row in data/history.db - created with the first message

    def reset(self):
        """New chat: the old one stays saved in History (data/history.db)."""
        self.history = []
        self.groups = set()
        self.session_id = None

    def load_session(self, session_id):
        """Continue an old chat from History: its messages become the agent's memory of this conversation."""
        from core import history
        s = history.get_session(session_id)
        if not s:
            return []
        msgs = history.messages(session_id)
        self.history = [{"role": "user" if m["role"] == "user" else "assistant", "content": m["text"]}
                        for m in msgs if m["role"] in ("user", "ai")]
        self.groups = set(g for g in (s.get("groups") or "").split(",") if g)
        self.session_id = session_id
        return msgs

    _fast_cache = (0.0, set())

    def _fast_ok(self):
        """Is the small fast model installed? (checked at most once a minute)"""
        name = config["fast_model"] if "fast_model" in config.data else ""
        if not name or config["mode"] == "cloud":
            return False
        t, have = Agent._fast_cache
        if time.time() - t > 60:
            try:
                have = set(local_brain().list_models())
            except Exception:
                have = set()
            Agent._fast_cache = (time.time(), have)
        return name in have or (name + ":latest") in have

    def _brain(self, escalate=False, fast=False, role=None):
        if escalate and config["mode"] != "local":
            c = cloud_brain()
            if c:
                return c
        if role in ("think", "code") and not escalate:          # AIBrain abilities (core/abilities.py)
            try:
                from core import abilities
                m = abilities.model_for(role)
                if m:
                    from core.llm import OllamaProvider
                    return OllamaProvider(m, think=(role == "think"))
            except Exception:
                pass
        if fast and not escalate and self._fast_ok():
            from core.llm import OllamaProvider
            return OllamaProvider(config["fast_model"])
        return main_brain()

    def run(self, user_text, attachments=None, shown=None):
        """FAST PATH first: plain photo/video edit commands with a file path run instantly with no AI brain
        (tools/quick_edit.py). Everything else goes to the brain as before."""
        try:
            from tools import quick_edit as _qe
            if _qe._files_in(user_text, attachments):
                try:
                    t0 = time.time()
                    runtime.emit("status", "Quick Edit (no AI brain needed)")
                    answer = _qe.run_command(user_text, attachments)
                except _qe.NoMatch:
                    answer = None
                except Exception as e:
                    answer = f"Quick Edit could not finish: {e}"
                if answer:
                    shown = shown or user_text
                    self.history.append({"role": "user", "content": user_text})
                    self.history.append({"role": "assistant", "content": answer})
                    try:
                        from core import history
                        if not self.session_id:
                            self.session_id = history.new_session(shown, self.source)
                        history.add_message(self.session_id, "user", shown)
                        history.add_message(self.session_id, "ai", answer)
                        history.add_task(self.session_id, shown, answer, [], time.time() - t0, "done", self.source)
                    except Exception:
                        pass
                    runtime.emit("answer", answer)
                    return answer
        except Exception:
            pass
        return self._run_llm(user_text, attachments, shown)

    def _run_llm(self, user_text, attachments=None, shown=None):
        """shown = the text to save in History (e.g. the phone message without the instructions around it)."""
        runtime.stop_event.clear()
        t0 = time.time()
        if attachments:
            user_text += "\n\nAttached files: " + ", ".join(attachments)
        shown = shown or user_text
        role = None
        try:
            from core import abilities
            role = abilities.detect(user_text, attachments)
            for pre in ("think:", "code:", "see:"):
                if user_text.lower().startswith(pre):
                    user_text = user_text[len(pre):].strip()
            if role == "vision":
                import re as _re
                imgs = [a for a in (attachments or []) if str(a).lower().endswith(abilities.IMG_EXT)]
                imgs += _re.findall(r"[A-Za-z]:\\[^\"'<>|\n]+?\.(?:png|jpe?g|webp|bmp)", user_text, flags=_re.I)
                if imgs:
                    runtime.emit("status", "Vision brain is looking at the picture...")
                    seen = abilities.see(imgs, user_text[:500])
                    user_text += "\n\n[Vision brain looked at the picture(s) and says:]\n" + seen[:6000]
                role = None
            if role:
                runtime.emit("status", f"AIBrain ability: {role}")
        except Exception:
            role = None
        sysmsg = build_system_prompt(user_text)
        try:                                   # LONG MEMORY on the SSD: older chats that match this question
            from core import longmem
            sysmsg += longmem.recall(user_text, 2500, [h.get("content", "") for h in self.history[-30:]])
        except Exception:
            pass
        if role == "code":
            sysmsg += ("\n\nMODE = CODING. Write complete, runnable code (Windows first: PowerShell, Python, batch). No placeholders. "
                       "Handle errors, short comments, say how to run it. Find the real cause before fixing a bug. "
                       "Never delete or change the system without a clear warning and a backup step.")
        elif role == "think":
            sysmsg += ("\n\nMODE = THINKING. Reason step by step, check your maths and logic, weigh the alternatives, "
                       "state risks and what you are unsure of, then give a clear decision or plan. Keep the final answer short.")
        messages = [{"role": "system", "content": sysmsg}]
        messages += self.history[-30:]
        messages.append({"role": "user", "content": user_text})
        start_len = len(messages)

        self.groups = registry.select_groups(user_text, self.groups)
        tools = registry.schemas(groups=self.groups)
        escalated = False
        errors = 0
        last_calls = []
        answer = ""
        try:
            for step in range(config["max_steps"]):
                runtime.check_stop()
                brain = self._brain(escalate=escalated, role=role,
                                    fast=(role is None and step < 3 and errors == 0 and len(user_text) <= int(config["fast_max_chars"] or 0)))
                runtime.emit("status", f"Thinking ({brain.name}: {getattr(brain, 'model', '')}) step {step + 1}")
                try:
                    reply = brain.chat(messages, tools=tools)
                except LLMError as e:
                    errors += 1
                    runtime.emit("error", str(e))
                    if not escalated and cloud_brain() and config["mode"] == "auto":
                        escalated = True
                        runtime.emit("status", "Local brain failed - switching to cloud expert")
                        continue
                    if errors >= 2:
                        answer = f"I could not reach my brain: {e}"
                        break
                    continue

                calls = reply["tool_calls"]
                if not calls:
                    answer = reply["content"] or "(done)"
                    break

                messages.append({"role": "assistant", "content": reply["content"], "tool_calls": calls})
                if reply["content"]:
                    runtime.emit("thought", reply["content"])

                # stuck detection: same calls 3 times in a row -> escalate
                sig = json.dumps([(c["name"], c["arguments"]) for c in calls], sort_keys=True, default=str)
                last_calls.append(sig)
                if len(last_calls) >= 3 and len(set(last_calls[-3:])) == 1:
                    if not escalated and config["mode"] == "auto" and cloud_brain():
                        escalated = True
                        runtime.emit("status", "Looks stuck - asking the cloud expert to take over")

                for c in calls:
                    runtime.check_stop()
                    runtime.emit("tool", f"{c['name']}({json.dumps(c['arguments'], ensure_ascii=False)[:300]})")
                    result = registry.call(c["name"], c["arguments"])
                    limit = config["max_tool_output_chars"]
                    if len(result) > limit:
                        result = result[:limit] + f"\n...[truncated {len(result) - limit} chars]"
                    runtime.emit("result", result[:1500])
                    messages.append({"role": "tool", "tool_call_id": c["id"], "name": c["name"], "content": result})
            else:
                answer = "I reached the maximum number of steps. Here is where I stopped - tell me to continue."
        except StopRequested:
            answer = "Stopped."
        finally:
            runtime.screen_mode_off()

        # keep a compact history: user + final answer (tool chatter dropped to save context)
        self.history.append({"role": "user", "content": user_text})
        self.history.append({"role": "assistant", "content": answer})
        try:
            from memory.db import memory
            memory.log_conversation(user_text, answer, messages[start_len:])
        except Exception:
            pass
        try:        # chat + task history (never lost when you press New chat)
            from core import history
            if not self.session_id:
                self.session_id = history.new_session(shown, self.source)
            history.add_message(self.session_id, "user", shown)
            history.add_message(self.session_id, "ai", answer)
            history.set_groups(self.session_id, self.groups)
            status = "stopped" if answer == "Stopped." else ("error" if answer.startswith("I could not reach") else "done")
            history.add_task(self.session_id, shown, answer, messages[start_len:], time.time() - t0, status, self.source)
        except Exception as e:
            runtime.emit("error", f"history not saved: {e}")
        runtime.emit("answer", answer)
        return answer
