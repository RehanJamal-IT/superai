"""
🖥 Hardware monitor - live CPU / RAM / GPU / NPU usage for Rehan's laptop.

CPU + RAM: psutil (always works).
GPU + NPU: Windows performance counters via win32pdh - the same source Task Manager uses. On an Intel
Core Ultra laptop the Arc iGPU shows up as "GPU Engine" and the NPU (if Windows exposes a counter) as an
"NPU Engine"/"Neural" object. If Windows does not expose an NPU counter, we say so honestly rather than
show a fake number.

NOTE (honest): SuperAI's local models run on Ollama, which uses the GPU or CPU - NEVER the NPU. This
monitor only shows how busy each part is; it does not route AI work to the NPU.
"""
import time

from core.runtime import runtime
from tools.registry import tool


def _engine_pct(obj):
    """Sum 'Utilization Percentage' across all instances of a PDH object (e.g. 'GPU Engine'). Capped 100."""
    import win32pdh
    q = win32pdh.OpenQuery()
    handles = []
    try:
        try:
            _items, instances = win32pdh.EnumObjectItems(None, None, obj, win32pdh.PERF_DETAIL_WIZARD)
        except Exception:
            return None
        seen = {}
        for inst in instances:
            seen[inst] = seen.get(inst, -1) + 1
            try:
                path = win32pdh.MakeCounterPath((None, obj, inst, None, seen[inst], "Utilization Percentage"))
                handles.append(win32pdh.AddCounter(q, path))
            except Exception:
                pass
        if not handles:
            return None
        win32pdh.CollectQueryData(q)
        time.sleep(0.15)
        win32pdh.CollectQueryData(q)
        total = 0.0
        for h in handles:
            try:
                _t, val = win32pdh.GetFormattedCounterValue(h, win32pdh.PDH_FMT_DOUBLE)
                total += max(0.0, val)
            except Exception:
                pass
        return round(min(total, 100.0), 1)
    finally:
        try:
            win32pdh.CloseQuery(q)
        except Exception:
            pass


def _find_npu_object():
    """Find a PDH object name that looks like an NPU/Neural engine, or None."""
    import win32pdh
    try:
        objs = win32pdh.EnumObjects(None, None, win32pdh.PERF_DETAIL_WIZARD, 0)
    except Exception:
        try:
            objs = win32pdh.EnumObjects(None, None, -1)
        except Exception:
            return None
    for name in objs or []:
        low = name.lower()
        if "npu" in low or "neural" in low or "ai engine" in low or "vpu" in low:
            return name
    return None


def _gpu_mem_mb():
    """Dedicated + shared GPU memory in use (MB), summed across adapters."""
    import win32pdh
    q = win32pdh.OpenQuery()
    try:
        total = 0.0
        got = False
        for counter in ("Dedicated Usage", "Shared Usage"):
            try:
                _items, instances = win32pdh.EnumObjectItems(None, None, "GPU Adapter Memory",
                                                             win32pdh.PERF_DETAIL_WIZARD)
            except Exception:
                return None
            seen = {}
            handles = []
            for inst in set(instances):
                try:
                    path = win32pdh.MakeCounterPath((None, "GPU Adapter Memory", inst, None, -1, counter))
                    handles.append(win32pdh.AddCounter(q, path))
                except Exception:
                    pass
            if handles:
                win32pdh.CollectQueryData(q)
                for h in handles:
                    try:
                        _t, val = win32pdh.GetFormattedCounterValue(h, win32pdh.PDH_FMT_LARGE)
                        total += max(0, val); got = True
                    except Exception:
                        pass
        return round(total / (1024 * 1024)) if got else None
    finally:
        try:
            win32pdh.CloseQuery(q)
        except Exception:
            pass


def snapshot():
    """Return a dict of live hardware usage. Keys may be None when a counter is unavailable."""
    import psutil
    vm = psutil.virtual_memory()
    out = {
        "cpu": psutil.cpu_percent(interval=None),
        "ram": vm.percent,
        "ram_used_gb": round(vm.used / 1e9, 1),
        "ram_total_gb": round(vm.total / 1e9, 1),
        "gpu": None, "gpu_mem_mb": None,
        "npu": None, "npu_name": None, "npu_available": False,
        "notes": [],
    }
    try:
        out["gpu"] = _engine_pct("GPU Engine")
        if out["gpu"] is None:
            out["notes"].append("GPU counter not available")
    except Exception:
        out["notes"].append("GPU counter error")
    try:
        out["gpu_mem_mb"] = _gpu_mem_mb()
    except Exception:
        pass
    try:
        npu_obj = _find_npu_object()
        if npu_obj:
            out["npu_name"] = npu_obj
            out["npu"] = _engine_pct(npu_obj)
            out["npu_available"] = out["npu"] is not None
        else:
            out["notes"].append("Windows exposes no NPU counter here - check Task Manager > Performance > NPU")
    except Exception:
        out["notes"].append("NPU counter error")
    return out


@tool("Show a live snapshot of this laptop's hardware usage: CPU, RAM, GPU (Intel Arc) and NPU if Windows "
      "reports it. Note: SuperAI's local AI runs on the GPU/CPU via Ollama, never the NPU.")
def hardware_status():
    s = snapshot()
    lines = [f"CPU: {s['cpu']:.0f}%",
             f"RAM: {s['ram']:.0f}%  ({s['ram_used_gb']} / {s['ram_total_gb']} GB)"]
    lines.append(f"GPU (Arc): {s['gpu']:.0f}%" if s['gpu'] is not None else "GPU: not reported")
    if s.get("gpu_mem_mb") is not None:
        lines.append(f"GPU memory in use: {s['gpu_mem_mb']} MB")
    if s.get("npu_available"):
        lines.append(f"NPU ({s['npu_name']}): {s['npu']:.0f}%")
    else:
        lines.append("NPU: not reported by Windows counters here (see Task Manager > Performance > NPU)")
    for n in s.get("notes", []):
        runtime.emit("status", n)
    return "\n".join(lines)
