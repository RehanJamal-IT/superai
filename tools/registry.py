"""Tool registry. Each tool = python function + JSON schema the brain can call."""
import inspect
import traceback

TOOLS = {}


def tool(description, params=None, required=None):
    """
    @tool("Read a file", {"path": ("string", "full path")}, required=["path"])
    params: {name: (type, description)} or {name: (type, description, extra_schema_dict)}
    """
    params = params or {}

    def deco(fn):
        props = {}
        for pname, spec in params.items():
            schema = {"type": spec[0], "description": spec[1]}
            if len(spec) > 2:
                schema.update(spec[2])
            props[pname] = schema
        if required is None:
            sig = inspect.signature(fn)
            req = [n for n, p in sig.parameters.items()
                   if p.default is inspect.Parameter.empty and n in params]
        else:
            req = required
        TOOLS[fn.__name__] = {
            "fn": fn, "group": GROUP_OF_MODULE.get(fn.__module__, "core"),
            "schema": {"type": "function", "function": {
                "name": fn.__name__, "description": description,
                "parameters": {"type": "object", "properties": props, "required": req}}},
        }
        return fn
    return deco


# Tool groups: the AI only gets the groups that fit the conversation (fewer tools = faster + smarter local model).
GROUP_OF_MODULE = {
    "tools.market": "market", "tools.market_pro": "market", "tools.journal": "market", "tools.backtest": "market",
    "tools.tutor": "market", "tools.autotrade": "market", "tools.signals": "market", "tools.chart_reader": "market", "tools.idea_card": "market", "tools.video_studio": "core", "tools.video_shorts": "core", "tools.video_ai": "core", "tools.quick_edit": "core", "tools.image_gen": "core", "tools.music_gen": "core", "tools.scene_video": "core", "tools.ai_video": "core", "tools.long_memory": "core", "tools.web_studio": "core", "tools.design_studio": "core", "tools.model3d": "core", "tools.web_design": "core", "tools.site_editor": "core", "tools.web_apps": "core",
    "tools.helpdesk": "it", "tools.ticket_inbox": "it", "tools.inventory": "it", "tools.monitor": "it",
    "tools.checklists": "it", "tools.cloud_backup": "phone", "tools.scripts": "it", "tools.m365": "it",
    "tools.jobs": "career", "tools.vendors": "it",
    "tools.phone_sync": "phone",
}
GROUP_WORDS = {
    "market": ["market", "forex", "gold", "silver", "wheat", "oil", "bitcoin", "btc", "eur", "usd", "gbp", "jpy",
               "xau", "xag", "trade", "trading", "buy", "sell", "chart", "price", "outlook", "predict", "prediction",
               "mt5", "pepperstone", "journal", "backtest", "lot", "stop-loss", "stop loss", "take profit", "alert",
               "calendar", "news", "session", "pip", "lesson", "سونا", "مارکیٹ", "ٹریڈ", "sona", "chandi", "brief",
               "digest", "morning"],
    "it": ["ticket", "helpdesk", "help desk", "issue", "printer", "intune", "m365", "office 365", "microsoft 365",
           "entra", "azure", "license", "licence", "device", "laptop", "compliance", "bitlocker", "mfa", "script",
           "powershell", "active directory", " ad ", "gpo", "user account", "it report", "monthly report",
           "outlook problem", "users", "technician", "sla", "digest", "morning", "brief", "inventory", "asset",
           "computer", "desktop", "monitor", "handover", "hand over", "return", "stock", "serial", "warranty",
           "autocad", "adobe", "software", "expiry", "expire", "joiner", "leaver", "new user", "onboarding",
           "offboarding", "network", "down", "uptime", "ping", "server", "firewall", "outage", "savings", "phishing"],
    "career": ["job", "jobs", "cv", "resume", "cover letter", "interview", "apply", "application", "vacancy",
               "career", "germany", "malta", "uk", "europe", "relocat", "salary", "linkedin", "نوکری", "naukri",
               "digest", "morning", "brief"],
    "phone": ["phone", "mobile", "sync", "android", "فون", "backup", "drive", "google drive"],
}


def select_groups(text, previous=None):
    t = " " + (text or "").lower() + " "
    groups = {"core"} | set(previous or ())
    for g, words in GROUP_WORDS.items():
        if any(w in t for w in words):
            groups.add(g)
    return groups


def schemas(names=None, groups=None):
    return [t["schema"] for n, t in TOOLS.items()
            if (names is None or n in names) and (groups is None or t.get("group", "core") in groups)]


def call(name, args):
    if name not in TOOLS:
        return f"ERROR: unknown tool '{name}'. Available: {', '.join(TOOLS)}"
    fn = TOOLS[name]["fn"]
    sig = inspect.signature(fn)
    clean = {k: v for k, v in (args or {}).items() if k in sig.parameters}
    try:
        result = fn(**clean)
        return result if isinstance(result, str) else repr(result)
    except Exception as e:
        from core.permissions import PermissionDenied
        if isinstance(e, PermissionDenied):
            return f"PERMISSION DENIED: {e}"
        return f"ERROR in {name}: {type(e).__name__}: {e}\n{traceback.format_exc(limit=2)}"


def load_all():
    """Import every tool module so they register themselves."""
    import importlib
    for mod in ("tools.files", "tools.data", "tools.web", "tools.computer",
                "tools.system", "tools.email_tools", "tools.office", "tools.coding", "tools.market", "tools.market_pro", "tools.tutor", "memory.tools",
                "tools.helpdesk", "tools.ticket_inbox", "tools.inventory", "tools.monitor", "tools.checklists", "tools.scripts", "tools.m365", "tools.jobs", "tools.journal", "tools.backtest",
                "tools.notify", "tools.daily", "tools.phone_sync", "tools.cloud_backup", "tools.connectors", "tools.autotrade", "tools.vendors", "tools.signals", "tools.chart_reader", "tools.idea_card", "tools.video_studio", "tools.video_shorts", "tools.video_ai", "tools.quick_edit", "tools.image_gen", "tools.music_gen", "tools.scene_video", "tools.ai_video", "tools.long_memory", "tools.web_studio", "tools.design_studio", "tools.model3d", "tools.web_design", "tools.site_editor", "tools.web_apps"):
        try:
            importlib.import_module(mod)
        except Exception as e:
            print(f"[SuperAI] could not load {mod}: {e}")
    return TOOLS


def _bundle_hint():  # pragma: no cover - never called
    """Static imports so the EXE builder (PyInstaller) packs every tool module."""
    import tools.files, tools.data, tools.web, tools.computer, tools.system, tools.email_tools  # noqa: F401,E401
    import tools.office, tools.coding, tools.market, tools.market_pro, tools.tutor, memory.tools  # noqa: F401,E401
    import tools.inventory, tools.monitor, tools.checklists, tools.geo, tools.cloud_backup  # noqa: F401,E401
    import tools.helpdesk, tools.ticket_inbox, tools.scripts, tools.m365, tools.jobs, tools.journal, tools.backtest  # noqa: F401,E401
    import tools.notify, tools.daily, tools.phone_sync, tools.telegram_bridge  # noqa: F401,E401
    import tools.connectors, tools.autotrade, tools.vendors, tools.signals, tools.chart_reader, tools.idea_card, tools.video_studio, tools.video_shorts, tools.video_ai, tools.quick_edit, tools.image_gen, tools.music_gen, tools.scene_video, tools.ai_video, tools.long_memory, tools.web_studio, tools.design_studio, tools.model3d, tools.web_design, tools.site_editor, tools.web_apps  # noqa: F401,E401
