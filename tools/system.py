"""System tools: run commands, install apps (ALWAYS asks you first), hardware info."""
import os
import platform
import subprocess
import sys

from core.permissions import permissions
from core.runtime import runtime
from tools.registry import tool

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def _run(cmd, timeout=300, shell="powershell"):
    if sys.platform == "win32" and shell == "powershell":
        args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd]
    else:
        args = cmd
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, shell=not isinstance(args, list),
                       encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    out = (p.stdout or "") + (("\nSTDERR:\n" + p.stderr) if p.stderr.strip() else "")
    return f"exit code {p.returncode}\n{out.strip()[:15000]}"


@tool("Run a PowerShell command on this PC (asks permission). Use for things no other tool can do.",
      {"command": ("string", "PowerShell command"), "timeout": ("integer", "seconds, default 300")})
def run_command(command, timeout=300):
    permissions.require("run_commands", f"Run PowerShell:\n{command}")
    runtime.check_stop()
    return _run(command, int(timeout or 300))


@tool("Run Python code for calculations, data work, automation (asks permission like run_command).",
      {"code": ("string", "Python code; print() the results")})
def run_python(code):
    permissions.require("run_commands", f"Run Python code:\n{code[:1500]}")
    from core.config import DATA_DIR
    path = os.path.join(DATA_DIR, "_tmp_script.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    cmd = [sys.executable, "--run-script", path] if getattr(sys, "frozen", False) else [sys.executable, path]
    p = subprocess.run(cmd,
                       capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW)
    return f"exit {p.returncode}\n{p.stdout[-12000:]}\n{p.stderr[-3000:]}"


@tool("Search for an app to install (Windows winget catalog). No permission needed.",
      {"name": ("string", "App name, e.g. 'VLC', '7zip', 'Visual Studio Code'")})
def search_app(name):
    return _run(f'winget search "{name}" --accept-source-agreements', 120)


@tool("Install an app with winget. ALWAYS asks the user for permission first.",
      {"winget_id": ("string", "Exact winget Id from search_app, e.g. VideoLAN.VLC")})
def install_app(winget_id):
    permissions.require("install_apps", f"INSTALL APPLICATION: {winget_id}\n(from the official winget catalog)")
    return _run(f'winget install --id "{winget_id}" -e --accept-package-agreements --accept-source-agreements',
                1800)


@tool("Uninstall an app with winget. ALWAYS asks permission.",
      {"winget_id": ("string", "winget Id or exact name")})
def uninstall_app(winget_id):
    permissions.require("install_apps", f"UNINSTALL APPLICATION: {winget_id}")
    return _run(f'winget uninstall --id "{winget_id}" -e', 1200)


@tool("Install a Python package or a local AI model (asks permission).",
      {"kind": ("string", "pip | ollama"), "name": ("string", "package name or model tag, e.g. 'qwen3:32b'")})
def install_package(kind, name):
    permissions.require("install_apps", f"INSTALL {kind.upper()} PACKAGE: {name}")
    if kind == "ollama":
        return _run(f"ollama pull {name}", 7200)
    return _run(f'"{sys.executable}" -m pip install {name}', 1800, shell="cmd")


@tool("Show hardware status: CPU, RAM, GPU (VRAM / load), disks, loaded AI models.")
def system_info():
    import psutil
    lines = [f"OS: {platform.platform()}",
             f"CPU: {platform.processor()} | cores {psutil.cpu_count()} | load {psutil.cpu_percent(interval=0.5)}%"]
    vm = psutil.virtual_memory()
    lines.append(f"RAM: {vm.used / 1e9:.1f}/{vm.total / 1e9:.1f} GB ({vm.percent}%)")
    try:
        g = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu",
                            "--format=csv,noheader"], capture_output=True, text=True, timeout=10,
                           creationflags=NO_WINDOW).stdout.strip()
        lines.append(f"GPU: {g}")
    except Exception:
        lines.append("GPU: nvidia-smi not found")
    for part in psutil.disk_partitions():
        try:
            u = psutil.disk_usage(part.mountpoint)
            lines.append(f"Disk {part.mountpoint}: {u.free / 1e9:.0f} GB free of {u.total / 1e9:.0f} GB")
        except Exception:
            pass
    try:
        import requests
        from core.config import config
        ps = requests.get(config["ollama_url"] + "/api/ps", timeout=3).json().get("models", [])
        lines.append("Loaded AI models: " + ", ".join(
            f"{m['name']} ({m.get('size_vram', 0) / 1e9:.1f} GB VRAM)" for m in ps) if ps else "Loaded AI models: none")
    except Exception:
        pass
    return "\n".join(lines)


@tool("List running programs using the most memory/CPU, or end one (ending asks permission).",
      {"kill_name": ("string", "Optional: process name to end, e.g. notepad.exe")})
def processes(kill_name=None):
    import psutil
    if kill_name:
        permissions.require("run_commands", f"End process {kill_name}")
        n = 0
        for p in psutil.process_iter(["name"]):
            if (p.info["name"] or "").lower() == kill_name.lower():
                p.terminate()
                n += 1
        return f"Ended {n} process(es) named {kill_name}"
    procs = sorted(psutil.process_iter(["name", "memory_info", "cpu_percent"]),
                   key=lambda p: p.info["memory_info"].rss if p.info["memory_info"] else 0, reverse=True)[:25]
    return "\n".join(f"{p.info['name']}: {p.info['memory_info'].rss / 1e6:.0f} MB" for p in procs
                     if p.info["memory_info"])
