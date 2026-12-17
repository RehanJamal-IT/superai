"""
Learning Center - SuperAI teaches Rehan step by step and quizzes him with multiple-choice questions.
Subjects: ITIL 4 Foundation, CCNA (200-301), AWS Cloud, Microsoft Intune, and German (A0 -> A2).
Lessons and quizzes are produced by the AI, grounded in a fixed curriculum so they stay on-syllabus.
Progress is saved in SuperAI\\data\\learn_progress.json.
"""
import json
import os
import re

from core.config import DATA_DIR
from tools.registry import tool

PROGRESS = os.path.join(DATA_DIR, "learn_progress.json")
BOOKS = {"ITIL v5": [
    ("Official Book (Learner Workbook)", os.path.join(DATA_DIR, "learn", "ITIL_v5_Official_Book.pdf")),
    ("Delegate Pack (slides)", os.path.join(DATA_DIR, "learn", "ITIL_v5_Delegate_Pack.pdf")),
], "German": [
    ("Basic German - Grammar & Workbook", os.path.join(DATA_DIR, "learn", "Basic_German_Grammar_Workbook.pdf")),
]}


def books(subject):
    """List of (label, path) for the PDFs that actually exist for this subject."""
    return [(lbl, p) for lbl, p in BOOKS.get(subject, []) if p and os.path.isfile(p)]


def book_path(subject):
    b = books(subject)
    return b[0][1] if b else ""


def open_book(subject, path=None):
    p = path or book_path(subject)
    if p and os.path.isfile(p):
        try:
            os.startfile(p)
            return True
        except Exception:
            pass
    return False

# ------------------------------------------------------------------ curriculum (id, title, grounding notes)
CURRICULA = {
    "ITIL v5": [
        ("1", "Key concepts of digital product & service management", "Digital product & service management and its purpose; goods, product, service, digital product, digital service; the ITIL Product & Service Lifecycle; value, value co-creation, cost, risk; utility (fit for purpose) vs warranty (fit for use); outputs vs outcomes."),
        ("2", "Service relationships", "Service provider & consumer roles (customer, user, sponsor); service offerings (goods, access to resources, service actions); the service relationship model: service provision, consumption and management."),
        ("3", "The ITIL Value System (ITIL VS)", "How the components work together to enable value from digital products & services; from opportunity/demand to value; parts: guiding principles, governance, value chain, practices, continual improvement and AI."),
        ("4", "Governance", "Directing, evaluating and monitoring the organisation; governing body vs management; how governance keeps the ITIL Value System aligned to strategy."),
        ("5", "ITIL Guiding Principles", "Focus on value; Start where you are; Progress iteratively with feedback; Collaborate & promote visibility; Think & work holistically; Keep it simple & practical; Optimize & automate - and how they help adopt and adapt service management."),
        ("6", "Value chain & ITIL management practices", "The ITIL Product & Service Lifecycle model and the value chain activities; overview of ITIL management practices such as incident, problem, change enablement, service desk, service request, service level, monitoring and continual improvement."),
        ("7", "Value streams: mapping & management", "What a value stream is; value stream mapping; the benefits of mapping and managing value streams to improve flow and remove waste."),
        ("8", "Continual improvement", "The continual improvement model and its steps; the continual improvement register; it is everyone's responsibility; its link to the guiding principles."),
        ("9", "The Four Dimensions of Product & Service Management", "Organisations & people; Information & technology (including AI); Partners & suppliers; Value streams & processes; plus external PESTLE factors - and why all four must be balanced."),
        ("10", "ITIL and other frameworks integration", "How AI affects ITIL and what AI Governance is; how ITIL interacts and integrates with other frameworks such as PRINCE2 and DevOps."),
    ],
    "CCNA": [
        ("1", "Network fundamentals", "Hosts, switches, routers, firewalls; LAN/WAN; topologies; bandwidth vs throughput; cables & connectors."),
        ("2", "OSI & TCP/IP models", "7 OSI layers and the 4-layer TCP/IP model; encapsulation; PDUs (frame, packet, segment)."),
        ("3", "IPv4 addressing & subnetting", "Classes, private ranges, CIDR, subnet masks, calculating subnets/hosts, default gateway."),
        ("4", "Switching: MAC, VLANs, trunking", "MAC address table; broadcast/collision domains; VLANs; 802.1Q trunks; access vs trunk ports."),
        ("5", "Spanning Tree & EtherChannel", "Loops; STP/RSTP root bridge, port states; PortFast; link aggregation (EtherChannel/LACP)."),
        ("6", "Routing basics & static routes", "How routers forward; routing table; directly connected, static and default routes; administrative distance."),
        ("7", "Dynamic routing (OSPF)", "OSPF single-area: router ID, neighbors, areas, cost/metric; vs distance-vector."),
        ("8", "IP services: DHCP, DNS, NAT", "DHCP DORA; DNS resolution; NAT/PAT; NTP; syslog basics."),
        ("9", "Wireless & WLAN basics", "SSID, AP, WLC, channels, 2.4 vs 5 GHz; WPA2/WPA3 security."),
        ("10", "Security & automation basics", "Port security, ACLs, AAA, DHCP snooping; and intro to automation/SDN, APIs, JSON."),
    ],
    "AWS": [
        ("1", "Cloud concepts", "What cloud is; IaaS/PaaS/SaaS; benefits (elasticity, pay-as-you-go, agility); CapEx vs OpEx."),
        ("2", "AWS global infrastructure", "Regions, Availability Zones, Edge locations; how to choose a region; high availability."),
        ("3", "IAM & security", "Users, groups, roles, policies; MFA; least privilege; the root account; access keys."),
        ("4", "Shared Responsibility Model", "AWS secures 'of' the cloud; you secure 'in' the cloud; who does what for EC2 vs S3 vs managed services."),
        ("5", "Compute: EC2, Lambda, containers", "EC2 instances & types, AMIs; serverless Lambda; ECS/EKS; when to use which."),
        ("6", "Storage: S3, EBS, EFS", "S3 object storage, buckets, storage classes; EBS block volumes; EFS file storage; backups."),
        ("7", "Networking: VPC basics", "VPC, subnets (public/private), route tables, internet gateway, security groups vs NACLs."),
        ("8", "Databases: RDS & DynamoDB", "Relational RDS (managed SQL) vs DynamoDB (NoSQL); Aurora; when to pick each."),
        ("9", "Pricing, billing & support", "Free tier, pricing models (on-demand/reserved/spot/savings plans); Cost Explorer, Budgets; support plans."),
        ("10", "Well-Architected & core services", "6 pillars (op excellence, security, reliability, performance, cost, sustainability); CloudWatch, CloudTrail."),
    ],
    "Intune": [
        ("1", "What is Intune / Endpoint Manager", "Cloud MDM/MAM; part of Microsoft Intune suite; licensing (M365 E3/E5, EMS); admin center."),
        ("2", "Device enrollment (Windows)", "Enrollment methods; Azure AD join vs register vs hybrid join; company portal; enrollment restrictions."),
        ("3", "Windows Autopilot", "Zero-touch provisioning; deployment profiles; Enrollment Status Page (ESP); hash/import devices."),
        ("4", "Compliance policies", "Define healthy device (BitLocker, password, OS version, Defender); noncompliant actions; grace period."),
        ("5", "Configuration profiles", "Settings catalog, templates, administrative templates; Wi-Fi/VPN/certificates; assign to groups."),
        ("6", "Conditional Access", "Azure AD CA: grant access only to compliant/joined devices; sign-in risk; MFA; block legacy auth."),
        ("7", "App deployment", "Win32 (.intunewin), Microsoft Store apps, LOB apps; required vs available vs uninstall; app protection policies."),
        ("8", "Endpoint security", "Defender for Endpoint integration; security baselines; antivirus, firewall, disk encryption (BitLocker) policies."),
        ("9", "Updates & Windows Update for Business", "Update rings, feature/quality updates, deadlines, pause; driver updates."),
        ("10", "Reporting & troubleshooting", "Device/app install status; sync; common enrollment errors; Company Portal logs; Intune reports."),
    ],
    "German": [
        ("1", "Unit 1: What's different in German (book p.1)", "Key differences from English: capitalised nouns, gender der/die/das, verb-second word order, cases; basic learning patterns."),
        ("2", "Unit 2: Verbs in the present tense (p.6)", "Regular verb stem + endings -e/-st/-t/-en/-t/-en (machen, wohnen, lernen); present also covers the near future."),
        ("3", "Unit 3: Verb variations & irregular verbs (p.12)", "Stem-vowel change in du/er-sie-es (e->i/ie, a->ae): sprechen->sprichst, fahren->faehrst; spelling tweaks."),
        ("4", "Unit 4: haben and sein (p.19)", "haben (habe, hast, hat, haben, habt, haben) and sein (bin, bist, ist, sind, seid, sind) - the two key verbs."),
        ("5", "Unit 5: Separable verbs (p.24)", "Prefix splits to the end: aufstehen -> ich stehe um 7 Uhr auf; common prefixes an-, auf-, ein-, mit-."),
        ("6", "Unit 6: Imperatives (p.30)", "Commands: du (Komm!), ihr (Kommt!), Sie (Kommen Sie!); separable verbs and sein/haben forms."),
        ("7", "Unit 7: Questions (p.36)", "W-questions (wer, was, wo, wann, wie, warum, woher, wohin) and yes/no questions with the verb first."),
        ("8", "Unit 8: Nouns and gender (p.42)", "der/die/das; nouns are capitalised; hints for guessing gender; always learn the article with the noun."),
        ("9", "Unit 9: Plural of nouns (p.50)", "Plural patterns (-e, -er, -(e)n, -s, umlaut); the plural article is always die."),
        ("10", "Unit 10: The four cases (p.56)", "Nominative, accusative, dative, genitive - what a case is and how it changes articles by the noun's role."),
        ("11", "Unit 11: The nominative case (p.62)", "The subject; der/die/das/die; also used after sein, werden, bleiben."),
        ("12", "Unit 12: The accusative case (p.65)", "The direct object; only masculine changes der->den, ein->einen; accusative verbs and prepositions."),
        ("13", "Unit 13: The dative case (p.70)", "Indirect object and after dative prepositions (mit, nach, bei, zu, von, aus); der->dem, die->der, das->dem, plural ->den(+n)."),
        ("14", "Unit 14: The genitive case (p.75)", "Possession ('of'): des/der with -s on masc/neuter nouns; genitive prepositions wegen, trotz, waehrend."),
        ("15", "Unit 15: Personal pronouns (p.79)", "ich/du/er/sie/es/wir/ihr/sie/Sie with accusative (mich, dich...) and dative (mir, dir...) forms."),
        ("16", "Unit 16: Possessive adjectives (p.87)", "mein, dein, sein, ihr, unser, euer, Ihr - endings match gender and case like ein/eine/einen."),
        ("17", "Unit 17: Reflexive verbs (p.92)", "sich verbs: ich wasche mich, du freust dich; accusative vs dative reflexive pronouns."),
        ("18", "Unit 18: Negatives (p.97)", "nicht (verbs/adjectives) vs kein/keine (nouns); where to place nicht."),
        ("19", "Unit 19: Comparison of adjectives & adverbs (p.102)", "comparative -er + als; superlative am ...-sten; irregulars gut-besser-am besten."),
        ("20", "Unit 20: Modal verbs (p.109)", "koennen, muessen, wollen, moegen (moechte), duerfen, sollen; modal conjugated + infinitive at the end."),
        ("21", "Unit 21: Present perfect (Perfekt) (p.116)", "haben/sein + past participle (ge...t / ge...en); everyday spoken past; sein for movement/change."),
        ("22", "Unit 22: Simple past (Praeteritum) (p.124)", "written/narrative past; regular -te endings and strong verbs; war, hatte, modals in simple past."),
        ("23", "Unit 23: The future tense (p.130)", "werden + infinitive at the end; present tense + a time word is often used for the future."),
        ("24", "Unit 24: Prepositions (p.135)", "accusative, dative and two-way (Wechsel) prepositions; movement=accusative, location=dative."),
        ("25", "Unit 25: Adjective endings (p.143)", "endings after der-words, ein-words, and with no article; depend on gender, case and number."),
        ("26", "Unit 26: Numbers and dates (p.151)", "cardinal/ordinal numbers, telling the time, days, months, writing the date."),
        ("27", "Unit 27: Conjunctions and clauses (p.158)", "coordinating (und, aber, oder, denn) vs subordinating (weil, dass, wenn - verb to the end)."),
        ("28", "Unit 28: Word order (p.167)", "verb-second rule, time-manner-place, position of nicht, verb to the end in subordinate clauses."),
    ],
}

SUBJECT_LABEL = {"ITIL v5": "📘 ITIL v5 Foundation", "CCNA": "🌐 CCNA (200-301)", "AWS": "☁️ AWS Cloud",
                 "Intune": "💻 Microsoft Intune", "German": "🇩🇪 German A0→A2"}


# ------------------------------------------------------------------ progress
def _load():
    try:
        return json.load(open(PROGRESS, encoding="utf-8"))
    except Exception:
        return {}


def _save(p):
    try:
        json.dump(p, open(PROGRESS, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    except Exception:
        pass


def subjects():
    return list(CURRICULA.keys())


def _topic(subject, tid):
    for t in CURRICULA.get(subject, []):
        if t[0] == str(tid):
            return {"id": t[0], "title": t[1], "notes": t[2]}
    return None


def topics(subject):
    p = _load().get(subject, {})
    out = []
    for tid, title, notes in CURRICULA.get(subject, []):
        d = p.get(tid, {})
        out.append({"id": tid, "title": title, "done": bool(d.get("done")), "score": d.get("score", "")})
    return out


def mark(subject, tid, score=""):
    p = _load()
    p.setdefault(subject, {})[str(tid)] = {"done": True, "score": score}
    _save(p)


def progress(subject):
    tp = topics(subject)
    done = sum(1 for t in tp if t["done"])
    return done, len(tp)


# ------------------------------------------------------------------ AI teaching + quiz
def _brain():
    from core.llm import main_brain
    return main_brain()


def teach(subject, tid, lang="en"):
    """lang: 'en' English, 'ur' Urdu (Urdu script, good for listening), 'de' German."""
    t = _topic(subject, tid)
    if not t:
        return "Topic not found."
    if subject == "German":
        sys = ("You are a friendly, patient German teacher for a beginner (A0-A2). Show German words with their "
               "meaning and a pronunciation hint, and 4-6 example sentences (German + meaning). "
               "End with '3 key points to remember'. If the topic shows a book page, tell the learner to open their "
               "Basic German book at that page/unit and do the exercises. Keep it focused.")
        if lang == "ur":
            sys += " Give the explanation in URDU (written in Urdu script); keep the German words in Latin letters."
        elif lang == "de":
            sys += " Give the lesson mostly in simple German, with short English meanings in brackets."
        else:
            sys += " Explain in simple English."
    else:
        if lang == "ur":
            sys = ("You are an expert, patient teacher. Teach this certification topic in simple URDU written in Urdu "
                   "script, for a working IT professional. Keep technical terms in English (in brackets). Use short "
                   "points and one real example. End with 3 key points. Keep it focused.")
        elif lang == "de":
            sys = ("You are an expert teacher. Teach this certification topic in simple German (A2), with short points "
                   "and one real example, then add a 3-line English summary. Keep it focused.")
        else:
            sys = ("You are an expert, patient teacher preparing a working IT professional for a certification. Teach "
                   "clearly with short paragraphs, bullet points and one real-world example. Be accurate and "
                   "on-syllabus. End with '3 key points to remember'. Keep it focused, not too long.")
    user = f"Teach this {subject} topic: '{t['title']}'. Ground it strictly in these points: {t['notes']}"
    try:
        from core.llm import strip_think
        r = _brain().chat([{"role": "system", "content": sys}, {"role": "user", "content": user}])
        txt = strip_think(r.get("content", "") or "")
        return txt or "(No lesson text came back - is the AI engine running? Check the Brain box.)"
    except Exception as e:
        return f"Could not reach the AI engine: {e}"


def _extract_json(s):
    s = s or ""
    m = re.search(r"\{.*\}", s, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    try:
        return json.loads(s)
    except Exception:
        return {}


def quiz(subject, tid, n=4, german=False):
    t = _topic(subject, tid)
    if not t:
        return []
    if subject == "German":
        lang = ("This tests GERMAN. Write each question in simple English, the 4 options in German, and the "
                "explanation in simple English.")
    elif german:
        lang = "Write the questions, the 4 options and the explanations in German."
    else:
        lang = "Write in clear, simple English."
    sysmsg = "You are an exam question writer. Output ONLY valid minified JSON. No prose, no markdown fences."
    user = (f"Create {n} multiple-choice questions that test understanding of this {subject} topic: '{t['title']}'. "
            f"Base them strictly on: {t['notes']}. {lang} "
            'Return EXACTLY this JSON shape: '
            '{"questions":[{"q":"...","options":["..","..","..",".."],"correct":0,"explain":"why"}]}. '
            '"correct" is the 0-based index of the right option. Exactly 4 options per question.')
    try:
        r = _brain().chat([{"role": "system", "content": sysmsg}, {"role": "user", "content": user}])
        data = _extract_json(r.get("content", ""))
        qs = data.get("questions") if isinstance(data, dict) else None
        out = []
        for q in (qs or []):
            opts = [str(o) for o in (q.get("options") or [])][:4]
            ci = q.get("correct")
            if len(opts) >= 2 and isinstance(ci, int) and 0 <= ci < len(opts):
                out.append({"q": str(q.get("q", "")).strip(), "options": opts,
                            "correct": int(ci), "explain": str(q.get("explain", "")).strip()})
        if out:
            return out[:n]
    except Exception:
        pass
    return _FALLBACK.get(subject, [])[:n]


# small offline fallback so a quiz still works if the AI engine is off
_FALLBACK = {
    "ITIL v5": [
        {"q": "In ITIL, 'warranty' means a service is...", "options": ["fit for purpose", "fit for use",
         "fully digital", "low cost"], "correct": 1,
         "explain": "Warranty = fit for use (availability, capacity, security, continuity). Utility = fit for purpose."},
        {"q": "Which is an ITIL Guiding Principle?", "options": ["Blame the supplier", "Keep it simple and practical",
         "Always build custom tools", "Avoid feedback"], "correct": 1, "explain": "One of the ITIL guiding principles."},
    ],
    "German": [
        {"q": "Which article is correct: ___ Frau (the woman)?", "options": ["der", "die", "das", "den"],
         "correct": 1, "explain": "Frau is feminine -> die Frau."},
        {"q": "'Ich heisse Rehan' means:", "options": ["I come from Rehan", "My name is Rehan",
         "I have Rehan", "I live in Rehan"], "correct": 1, "explain": "heissen = to be called/named."},
    ],
}


# ------------------------------------------------------------------ chat/voice tools
@tool("Learning Center: list subjects (ITIL 4, CCNA, AWS, Intune, German) and the user's progress.")
def learn_subjects():
    out = ["Learning Center progress:"]
    for s in subjects():
        d, tot = progress(s)
        out.append(f"  {SUBJECT_LABEL.get(s, s)}: {d}/{tot} topics done")
    out.append("Open the 🎓 Learn tab, or say 'teach me ITIL topic 3' / 'quiz me on German numbers'.")
    return "\n".join(out)


@tool("Teach one Learning Center topic. subject = ITIL 4 / CCNA / AWS / Intune / German; topic = the topic number.",
      {"subject": ("string", "ITIL 4 / CCNA / AWS / Intune / German"), "topic": ("string", "topic number e.g. 3"),
       "german": ("boolean", "also explain in German")})
def learn_teach(subject, topic, german=False):
    return teach(subject, str(topic), "de" if german else "en")
