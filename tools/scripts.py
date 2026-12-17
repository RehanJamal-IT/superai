"""
SCRIPT LIBRARY - safe PowerShell for Rehan (he does not write scripts himself).

Flow:  he describes the job in his own words -> SuperAI writes the script and explains every line ->
       script_check: automatic risk scan (what it CHANGES / DELETES / where it connects) ->
       script_test: TEST MODE run (-WhatIf on every command: shows what WOULD happen, changes nothing) ->
       script_run: the real run, only after his permission popup.
Every script is saved in data/scripts/ with its description, so good scripts can be reused any time.
"""
import json
import os
import re
import subprocess
import sys
import time

from core.config import DATA_DIR
from core.permissions import permissions
from core.runtime import runtime
from tools.registry import tool

DIR = os.path.join(DATA_DIR, "scripts")
INDEX = os.path.join(DIR, "index.json")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

RISK_RULES = [
    ("DELETES", r"\b(Remove-\w+|Clear-\w+|rm |del |rmdir|Format-Volume|Clear-Disk|Remove-Item)"),
    ("DISABLES / STOPS", r"\b(Disable-\w+|Stop-\w+|Suspend-\w+|Restart-Computer|Stop-Computer|shutdown)"),
    ("CHANGES settings / accounts", r"\b(Set-\w+|Add-\w+|New-\w+|Enable-\w+|Rename-\w+|Move-\w+|Grant-\w+|"
                                    r"Revoke-\w+|Reset-\w+|Unlock-\w+|Install-\w+|Uninstall-\w+|Update-\w+)"),
    ("REGISTRY", r"(HKLM:|HKCU:|reg add|reg delete)"),
    ("NETWORK / DOWNLOAD", r"(Invoke-WebRequest|Invoke-RestMethod|iwr |curl |wget |Start-BitsTransfer|"
                           r"Net\.WebClient|DownloadString|DownloadFile)"),
    ("RUNS hidden / encoded code", r"(-EncodedCommand|FromBase64String|Invoke-Expression|\biex\b)"),
    ("REMOTE computers", r"(Invoke-Command|Enter-PSSession|-ComputerName)"),
    ("SENDS email", r"(Send-MailMessage|Send-MgUserMail)"),
    ("STARTS other programs", r"(Start-Process|cmd(\.exe)? /c|\.exe\b|^& )"),
]


def _index():
    os.makedirs(DIR, exist_ok=True)
    try:
        with open(INDEX, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_index(ix):
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump(ix, f, indent=2)


def _safe_name(name):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name.strip())[:60] or f"script_{int(time.time())}"


def save(name, code, description="", explanation=""):
    name = _safe_name(name)
    os.makedirs(DIR, exist_ok=True)
    path = os.path.join(DIR, name + ".ps1")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write(code.replace("\r\n", "\n"))
    ix = _index()
    old = ix.get(name, {})
    ix[name] = {"description": description or old.get("description", ""), "explanation": explanation or old.get("explanation", ""),
                "created": old.get("created", time.time()), "updated": time.time(), "path": path,
                "runs": old.get("runs", 0), "last_result": old.get("last_result", ""), "risk": check(code)["level"]}
    _save_index(ix)
    return name, path


def load(name):
    ix = _index()
    if name not in ix:
        raise ValueError(f"No script '{name}'. Saved: {', '.join(ix) or 'none'}")
    with open(ix[name]["path"], encoding="utf-8-sig") as f:
        return f.read(), ix[name]


def delete(name):
    ix = _index()
    if name in ix:
        try:
            os.replace(ix[name]["path"], ix[name]["path"] + ".deleted")
        except Exception:
            pass
        ix.pop(name)
        _save_index(ix)


def check(code):
    """Static risk scan: which lines change / delete / connect."""
    findings = []
    for i, line in enumerate(code.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        for label, rx in RISK_RULES:
            if re.search(rx, s, re.I):
                findings.append((i, label, s[:140]))
    labels = {f[1] for f in findings}
    if labels & {"DELETES", "RUNS hidden / encoded code", "DISABLES / STOPS"}:
        level = "HIGH"
    elif labels:
        level = "MEDIUM"
    else:
        level = "LOW (only reads / shows information)"
    return {"level": level, "findings": findings}


def _run(code, test, timeout=600):
    os.makedirs(DIR, exist_ok=True)
    tmp = os.path.join(DIR, "_run_tmp.ps1")
    head = ""
    if test:
        # TEST MODE: every command that supports -WhatIf only PRINTS what it would do
        head = ("$PSDefaultParameterValues['*:WhatIf'] = $true\n"
                "Write-Host '=== TEST MODE (-WhatIf): nothing is really changed ===' -ForegroundColor Yellow\n")
    with open(tmp, "w", encoding="utf-8-sig") as f:
        f.write(head + code)
    p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", tmp],
                       capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW)
    out = (p.stdout or "") + (("\nERRORS:\n" + p.stderr) if (p.stderr or "").strip() else "")
    return p.returncode, out.strip()[-15000:]


def run(name, test=True):
    code, meta = load(name)
    chk = check(code)
    what = "TEST run (-WhatIf, changes nothing)" if test else "REAL run"
    risky = "\n".join(f"line {n}: {lab}: {s}" for n, lab, s in chk["findings"][:12]) or "no risky lines found"
    permissions.require("run_commands", f"{what} of script '{name}' - risk {chk['level']}\n"
                                        f"{meta.get('description', '')}\n{risky}")
    runtime.check_stop()
    rc, out = _run(code, test)
    ix = _index()
    if name in ix:
        ix[name]["runs"] = ix[name].get("runs", 0) + (0 if test else 1)
        ix[name]["last_result"] = f"{'test' if test else 'run'} {time.strftime('%Y-%m-%d %H:%M')} exit {rc}"
        _save_index(ix)
    return rc, out


# ------------------------------------------------------------------ AI tools
@tool("SAVE a PowerShell script in his script library (write the full script; explain in plain words what each "
      "part does). Then use script_check and script_test before any real run.",
      {"name": ("string", "short name e.g. Find_Inactive_Users"), "code": ("string", "full PowerShell script"),
       "description": ("string", "what the script does, one sentence"),
       "explanation": ("string", "simple line-by-line explanation for Rehan")}, required=["name", "code"])
def script_save(name, code, description="", explanation=""):
    n, path = save(name, code, description, explanation)
    chk = check(code)
    return (f"Saved '{n}' ({path}). Risk: {chk['level']}\n"
            + "\n".join(f"  line {i}: {lab}: {s}" for i, lab, s in chk["findings"][:15]))


@tool("List his saved scripts with description and risk level.")
def script_list():
    ix = _index()
    if not ix:
        return "No saved scripts yet."
    return "\n".join(f"- {n}: {m.get('description', '')} [risk {m.get('risk', '?')}] runs {m.get('runs', 0)}"
                     for n, m in sorted(ix.items()))


@tool("Show a saved script (code + explanation) and its automatic RISK SCAN.",
      {"name": ("string", "script name")}, required=["name"])
def script_check(name):
    code, meta = load(name)
    chk = check(code)
    lines = [f"Script '{name}': {meta.get('description', '')}", f"RISK: {chk['level']}"]
    lines += [f"  line {i}: {lab}: {s}" for i, lab, s in chk["findings"]]
    if meta.get("explanation"):
        lines += ["Explanation:", meta["explanation"]]
    numbered = "\n".join(f"{i:3d}  {l}" for i, l in enumerate(code.splitlines(), 1))
    return "\n".join(lines) + "\n\nCode:\n" + numbered[:12000]


@tool("TEST a saved script safely: runs with -WhatIf so commands only SHOW what they would change (asks permission "
      "if the script has risky lines). Use before every real run.",
      {"name": ("string", "script name")}, required=["name"])
def script_test(name):
    rc, out = run(name, test=True)
    return f"TEST run finished (exit {rc}). Nothing was changed by commands that support -WhatIf.\n{out}"


@tool("RUN a saved script for real (always asks his permission first, showing the risky lines).",
      {"name": ("string", "script name")}, required=["name"])
def script_run(name):
    rc, out = run(name, test=False)
    return f"Script finished (exit {rc}).\n{out}"
