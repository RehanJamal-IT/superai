"""
MICROSOFT 365 / INTUNE / ENTRA - READ-ONLY reports through Microsoft Graph.

SuperAI only READS (devices, compliance, licenses, MFA, users). It cannot change anything in the tenant:
the app registration gets read-only permissions only (see M365_SETUP.md).

Login: "device code" - SuperAI shows a short code, you open microsoft.com/devicelogin, sign in with your admin
account and approve. The login is kept on this PC (data/m365_token.json) and refreshed automatically.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
import webbrowser

import requests

from core.config import config, DATA_DIR
from core.permissions import permissions
from core.runtime import runtime
from tools.registry import tool

TOKEN_FILE = os.path.join(DATA_DIR, "m365_token.json")
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ("offline_access User.Read User.Read.All Directory.Read.All Device.Read.All "
          "DeviceManagementManagedDevices.Read.All Reports.Read.All AuditLog.Read.All Organization.Read.All")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
SETUP_HELP = ("Microsoft 365 is not connected yet. One-time setup (10 min): see M365_SETUP.md in the SuperAI folder "
              "- register an app in Entra (read-only Graph permissions), then put Tenant ID and Client ID in "
              "SuperAI > IT window > Connections and press 'Sign in to Microsoft 365'.")


def _ids():
    tenant, client = config.get("m365_tenant_id", ""), config.get("m365_client_id", "")
    if not tenant or not client:
        raise RuntimeError(SETUP_HELP)
    return tenant, client


def _save_token(tok):
    tok["expires_at"] = time.time() + int(tok.get("expires_in", 3600)) - 120
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        json.dump(tok, f)


def start_login():
    """Step 1: returns {'user_code', 'verification_uri', 'message', 'device_code', 'interval'}."""
    tenant, client = _ids()
    r = requests.post(f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/devicecode",
                      data={"client_id": client, "scope": SCOPES}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Microsoft login error: {r.text[:300]}")
    return r.json()


def finish_login(flow, timeout=900):
    """Step 2: waits until you approved in the browser. Returns the signed-in user."""
    tenant, client = _ids()
    end = time.time() + min(timeout, int(flow.get("expires_in", 900)))
    interval = int(flow.get("interval", 5))
    while time.time() < end:
        time.sleep(interval)
        r = requests.post(f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
                          data={"grant_type": "urn:ietf:params:oauth:grant-type:device_code", "client_id": client,
                                "device_code": flow["device_code"]}, timeout=30)
        j = r.json()
        if r.status_code == 200:
            _save_token(j)
            me = graph("/me", select="displayName,userPrincipalName")
            return me
        err = j.get("error")
        if err == "authorization_pending":
            continue
        if err == "slow_down":
            interval += 5
            continue
        raise RuntimeError(f"Login failed: {j.get('error_description', err)[:300]}")
    raise RuntimeError("Login timed out - try again.")


def _token():
    if not os.path.exists(TOKEN_FILE):
        raise RuntimeError(SETUP_HELP)
    with open(TOKEN_FILE, encoding="utf-8") as f:
        tok = json.load(f)
    if time.time() < tok.get("expires_at", 0):
        return tok["access_token"]
    tenant, client = _ids()
    r = requests.post(f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
                      data={"grant_type": "refresh_token", "client_id": client, "refresh_token": tok["refresh_token"],
                            "scope": SCOPES}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError("Microsoft 365 login expired - sign in again (IT window > Connections).")
    _save_token(r.json())
    return r.json()["access_token"]


def connected():
    try:
        _token()
        return True
    except Exception:
        return False


def graph(path, select=None, flt=None, top=None, all_pages=True, eventual=False):
    """GET from Graph (read-only). Returns dict for single objects or list for collections."""
    url = path if path.startswith("http") else GRAPH + path
    params = {}
    if select:
        params["$select"] = select
    if flt:
        params["$filter"] = flt
    if top:
        params["$top"] = top
    headers = {"Authorization": f"Bearer {_token()}"}
    if eventual:
        headers["ConsistencyLevel"] = "eventual"
        params["$count"] = "true"
    out = []
    while url:
        r = requests.get(url, headers=headers, params=params, timeout=60)
        if r.status_code == 403:
            raise RuntimeError(f"No permission for {path} - check the app permissions + admin consent "
                               f"(or this needs an Entra ID P1 licence). {r.text[:200]}")
        if r.status_code != 200:
            raise RuntimeError(f"Graph error {r.status_code} on {path}: {r.text[:300]}")
        j = r.json()
        if "value" not in j:
            return j
        out += j["value"]
        url = j.get("@odata.nextLink") if all_pages else None
        params = {}
    return out


def _days_ago(iso):
    if not iso:
        return None
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return (dt.datetime.now(dt.timezone.utc) - t).days
    except Exception:
        return None


# ------------------------------------------------------------------ reports (each returns list of dict rows)
def intune_devices():
    rows = graph("/deviceManagement/managedDevices",
                 select="deviceName,userPrincipalName,userDisplayName,operatingSystem,osVersion,complianceState,"
                        "lastSyncDateTime,isEncrypted,model,manufacturer,serialNumber,enrolledDateTime,"
                        "freeStorageSpaceInBytes,totalStorageSpaceInBytes")
    out = []
    for d in rows:
        free = d.get("freeStorageSpaceInBytes") or 0
        total = d.get("totalStorageSpaceInBytes") or 0
        problems = []
        if d.get("complianceState") not in ("compliant",):
            problems.append(f"compliance: {d.get('complianceState')}")
        days = _days_ago(d.get("lastSyncDateTime"))
        if days is not None and days > 7:
            problems.append(f"no sync for {days} days")
        if d.get("operatingSystem", "").lower().startswith("windows") and d.get("isEncrypted") is False:
            problems.append("NOT encrypted (BitLocker)")
        if total and free / total < 0.1:
            problems.append(f"disk almost full ({free / 1e9:.0f} GB free)")
        out.append({"Device": d.get("deviceName"), "User": d.get("userDisplayName") or d.get("userPrincipalName"),
                    "OS": f"{d.get('operatingSystem', '')} {d.get('osVersion', '')}", "Model": d.get("model"),
                    "Serial": d.get("serialNumber"), "Compliance": d.get("complianceState"),
                    "Last sync (days)": days, "Encrypted": d.get("isEncrypted"),
                    "Problems": "; ".join(problems) or "OK"})
    return out


def not_in_intune():
    """Entra (Azure AD) Windows devices that are NOT managed by Intune."""
    rows = graph("/devices", select="displayName,operatingSystem,operatingSystemVersion,trustType,isManaged,"
                                    "isCompliant,approximateLastSignInDateTime,accountEnabled")
    out = []
    for d in rows:
        if not (d.get("operatingSystem") or "").lower().startswith("windows") or d.get("isManaged"):
            continue
        out.append({"Device": d.get("displayName"), "OS": f"{d.get('operatingSystem')} {d.get('operatingSystemVersion', '')}",
                    "Join type": {"AzureAd": "Entra joined", "ServerAd": "Hybrid (AD) joined",
                                  "Workplace": "Registered"}.get(d.get("trustType"), d.get("trustType")),
                    "Last sign-in (days)": _days_ago(d.get("approximateLastSignInDateTime")),
                    "Enabled": d.get("accountEnabled")})
    return sorted(out, key=lambda r: (r["Last sign-in (days)"] is None, r["Last sign-in (days)"] or 0))


def licenses():
    names = {"O365_BUSINESS_PREMIUM": "Microsoft 365 Business Standard", "SPB": "Microsoft 365 Business Premium",
             "O365_BUSINESS_ESSENTIALS": "Microsoft 365 Business Basic", "ENTERPRISEPACK": "Office 365 E3",
             "SPE_E3": "Microsoft 365 E3", "SPE_E5": "Microsoft 365 E5", "EXCHANGESTANDARD": "Exchange Online Plan 1",
             "STANDARDPACK": "Office 365 E1", "INTUNE_A": "Intune Plan 1", "AAD_PREMIUM": "Entra ID P1",
             "POWER_BI_STANDARD": "Power BI (free)", "FLOW_FREE": "Power Automate Free", "TEAMS_EXPLORATORY": "Teams Exploratory"}
    out = []
    for s in graph("/subscribedSkus"):
        total = (s.get("prepaidUnits") or {}).get("enabled", 0)
        used = s.get("consumedUnits", 0)
        sku = s.get("skuPartNumber")
        out.append({"Licence": names.get(sku, sku), "SKU": sku, "Bought": total, "Assigned": used,
                    "Unused": total - used, "Status": s.get("capabilityStatus")})
    return sorted(out, key=lambda r: -r["Unused"])


def mfa_status():
    rows = graph("/reports/authenticationMethods/userRegistrationDetails",
                 select="userPrincipalName,userDisplayName,isMfaRegistered,isAdmin,methodsRegistered,userType")
    out = [{"User": r.get("userDisplayName"), "UPN": r.get("userPrincipalName"),
            "MFA registered": r.get("isMfaRegistered"), "Admin": r.get("isAdmin"),
            "Methods": ", ".join(r.get("methodsRegistered") or [])}
           for r in rows if r.get("userType", "member") == "member"]
    return sorted(out, key=lambda r: (r["MFA registered"], not r["Admin"]))


def stale_users(days=60):
    """Licensed, enabled users who did not sign in for N days (needs Entra ID P1 for sign-in data)."""
    rows = graph("/users", select="displayName,userPrincipalName,accountEnabled,assignedLicenses,signInActivity,"
                                  "createdDateTime,jobTitle,department")
    out = []
    for u in rows:
        if not u.get("accountEnabled") or not u.get("assignedLicenses"):
            continue
        last = (u.get("signInActivity") or {}).get("lastSignInDateTime")
        d = _days_ago(last)
        if d is None or d >= int(days):
            out.append({"User": u.get("displayName"), "UPN": u.get("userPrincipalName"),
                        "Department": u.get("department"), "Last sign-in (days)": d if d is not None else "never",
                        "Licences": len(u.get("assignedLicenses") or [])})
    return out


def ad_computers_not_in_intune():
    """On-premises AD computers (needs RSAT ActiveDirectory module on this PC) missing from Intune."""
    permissions.require("run_commands", "Read the computer list from Active Directory (read-only Get-ADComputer)")
    ps = ("Import-Module ActiveDirectory; Get-ADComputer -Filter 'Enabled -eq $true' -Properties "
          "LastLogonDate,OperatingSystem | Where-Object {$_.OperatingSystem -like '*Windows 1*'} | "
          "Select-Object Name,OperatingSystem,@{n='LastLogon';e={$_.LastLogonDate.ToString('yyyy-MM-dd')}} | "
          "ConvertTo-Json -Compress")
    p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=180,
                       encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    if p.returncode != 0 or not p.stdout.strip():
        raise RuntimeError("Could not read AD (is RSAT 'Active Directory module' installed and this PC on the "
                           f"domain?): {p.stderr[:300]}")
    ad = json.loads(p.stdout)
    ad = ad if isinstance(ad, list) else [ad]
    managed = {(d["Device"] or "").upper() for d in intune_devices()}
    return [{"Computer": c["Name"], "OS": c.get("OperatingSystem"), "Last logon": c.get("LastLogon")}
            for c in ad if c["Name"].upper() not in managed]


REPORTS = {
    "intune": ("Intune devices (problems first)", lambda: sorted(intune_devices(), key=lambda r: r["Problems"] == "OK")),
    "not_in_intune": ("Windows devices in Entra NOT managed by Intune", not_in_intune),
    "ad_not_in_intune": ("AD computers NOT in Intune", ad_computers_not_in_intune),
    "licenses": ("Licences (unused first)", licenses),
    "mfa": ("Users without MFA first", mfa_status),
    "stale": ("Licensed users not signed in for 60+ days", stale_users),
}


def _table_text(title, rows, limit=60):
    if not rows:
        return f"{title}: nothing found."
    cols = list(rows[0].keys())
    lines = [f"{title} ({len(rows)}):", " | ".join(cols)]
    lines += [" | ".join(str(r.get(c, "")) for c in cols) for r in rows[:limit]]
    if len(rows) > limit:
        lines.append(f"... {len(rows) - limit} more (see the IT window)")
    return "\n".join(lines)


# ------------------------------------------------------------------ AI tools
@tool("Microsoft 365 / INTUNE read-only report. report: intune (all managed devices + problems: not compliant, "
      "no sync, no BitLocker, disk full) / not_in_intune (Windows devices not enrolled) / ad_not_in_intune / "
      "licenses (bought vs used, unused first) / mfa (users without MFA) / stale (licensed users not signing in).",
      {"report": ("string", "intune | not_in_intune | ad_not_in_intune | licenses | mfa | stale")}, required=["report"])
def m365_report(report="intune"):
    key = (report or "intune").lower().strip()
    if key not in REPORTS:
        return f"Unknown report. Choose: {', '.join(REPORTS)}"
    runtime.emit("status", f"Reading Microsoft 365: {key}...")
    title, fn = REPORTS[key]
    rows = fn()
    if key == "intune":
        bad = [r for r in rows if r["Problems"] != "OK"]
        title += f" - {len(bad)} with problems of {len(rows)}"
    return _table_text(title, rows)


@tool("Microsoft 365 health overview in one go: devices with problems, devices not in Intune, unused licences, "
      "users without MFA.")
def m365_overview():
    parts = []
    for key in ("intune", "not_in_intune", "licenses", "mfa"):
        try:
            title, fn = REPORTS[key]
            rows = fn()
            if key == "intune":
                rows = [r for r in rows if r["Problems"] != "OK"]
                title = "Intune devices WITH PROBLEMS"
            if key == "mfa":
                rows = [r for r in rows if not r["MFA registered"]]
                title = "Users WITHOUT MFA"
            if key == "licenses":
                rows = [r for r in rows if r["Unused"] > 0]
                title = "Licences with unused seats"
            parts.append(_table_text(title, rows, 25))
        except Exception as e:
            parts.append(f"{key}: {e}")
    return "\n\n".join(parts)


def open_browser_login():
    flow = start_login()
    webbrowser.open(flow.get("verification_uri", "https://microsoft.com/devicelogin"))
    return flow


# ------------------------------------------------------------------ licence money (for management)
def license_savings(days=60):
    """Unused seats + licensed users who don't sign in -> money per month / year (prices you type once)."""
    prices = config.get("license_prices") or {}          # {SKU: monthly price per user}
    cur = config.get("license_currency") or "AED"
    rows = licenses()
    out, total = [], 0.0
    for r in rows:
        p = float(prices.get(r["SKU"], 0) or 0)
        money = max(r["Unused"], 0) * p
        total += money
        out.append({"Licence": r["Licence"], "SKU": r["SKU"], "Bought": r["Bought"], "Assigned": r["Assigned"],
                    "Unused": r["Unused"], "Price/month": p or "?", "Unused cost/month": round(money, 2)})
    stale = []
    try:
        stale = stale_users(days)
    except Exception:
        pass
    return {"rows": out, "unused_month": round(total, 2), "currency": cur, "stale": stale,
            "missing_prices": [r["SKU"] for r in rows if not prices.get(r["SKU"]) and r["Unused"] > 0]}


@tool("LICENCE SAVINGS for management: unused Microsoft 365 licences and licensed users who did not sign in for "
      "60 days, with the money per month and per year (uses the prices typed in IT desk > Microsoft 365).")
def m365_license_savings():
    s = license_savings()
    lines = [f"Unused licences cost about {s['unused_month']:,.0f} {s['currency']}/month "
             f"({s['unused_month'] * 12:,.0f} {s['currency']}/year):"]
    lines += [f"- {r['Licence']}: {r['Unused']} unused x {r['Price/month']} = {r['Unused cost/month']}"
              for r in s["rows"] if r["Unused"] > 0]
    if s["stale"]:
        lines.append(f"{len(s['stale'])} licensed users did not sign in for 60+ days (remove licence after checking "
                     "with HR): " + ", ".join(f"{u['User']} ({u['Last sign-in (days)']})" for u in s["stale"][:25]))
    if s["missing_prices"]:
        lines.append("Prices missing for: " + ", ".join(s["missing_prices"]) + " (IT desk > Microsoft 365 > Prices)")
    return "\n".join(lines)
