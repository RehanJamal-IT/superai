"""
GEO - turns the GPS line from the IT Help app ("GPS: 24.49650,54.38300 (±12 m, 1 min ago)") into a place:

1. YOUR named places first (offices, sites, warehouses) - you name a spot once in the ticket view
   ("📍 Name this place"), every later ticket near it shows that name, e.g. "C2 Tower (60 m)".
2. Otherwise the street / area from OpenStreetMap (free, no key), e.g. "Al Reem Island, Abu Dhabi".
3. Otherwise just the coordinates. A map link is always shown.
Results are cached in data/geo_cache.json (OpenStreetMap is asked at most once per spot).
"""
import json
import math
import os
import re
import threading
import time

import requests

from core.config import config, DATA_DIR

CACHE = os.path.join(DATA_DIR, "geo_cache.json")
_lock = threading.Lock()
_last_call = [0.0]
GPS_RE = re.compile(r"(-?\d{1,2}\.\d{3,})\s*,\s*(-?\d{1,3}\.\d{3,})(?:\s*\(±?\s*(\d+)\s*m)?")


def parse(text):
    """'24.4965,54.383 (±12 m…)' -> (lat, lon, accuracy_m) or None."""
    m = GPS_RE.search(text or "")
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon, int(m.group(3)) if m.group(3) else None


def distance_m(lat1, lon1, lat2, lon2):
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def map_url(lat, lon):
    return f"https://www.google.com/maps?q={lat:.5f},{lon:.5f}"


# ------------------------------------------------------------------ your named places
def places():
    return list(config.get("helpdesk_places") or [])


def add_place(name, lat, lon, radius=300):
    ps = [p for p in places() if p.get("name", "").lower() != name.strip().lower()]
    ps.append({"name": name.strip(), "lat": round(lat, 6), "lon": round(lon, 6), "r": int(radius)})
    config.set("helpdesk_places", ps)


def delete_place(name):
    config.set("helpdesk_places", [p for p in places() if p.get("name") != name])


def nearest_place(lat, lon):
    best = None
    for p in places():
        d = distance_m(lat, lon, p["lat"], p["lon"])
        if d <= p.get("r", 300) and (best is None or d < best[1]):
            best = (p["name"], d)
    return best


# ------------------------------------------------------------------ OpenStreetMap (free)
def _cache():
    try:
        with open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def reverse(lat, lon):
    """Area / street name from OpenStreetMap Nominatim (max 1 request per second, cached)."""
    key = f"{lat:.4f},{lon:.4f}"                      # ~10 m grid
    with _lock:
        c = _cache()
        if key in c:
            return c[key]
        wait = 1.1 - (time.time() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()
        try:
            r = requests.get("https://nominatim.openstreetmap.org/reverse",
                             params={"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 17, "accept-language": "en"},
                             headers={"User-Agent": "SuperAI-helpdesk/1.0 (IT department tool)"}, timeout=15)
            r.raise_for_status()
            a = r.json().get("address", {})
            parts = [a.get(k) for k in ("building", "amenity", "road", "neighbourhood", "suburb", "quarter")]
            parts = [p for p in parts if p][:3]
            city = a.get("city") or a.get("town") or a.get("village") or a.get("state") or ""
            name = ", ".join(dict.fromkeys(parts + ([city] if city else [])))
            name = name or r.json().get("display_name", "")[:80]
        except Exception:
            return None
        c[key] = name
        try:
            with open(CACHE, "w", encoding="utf-8") as f:
                json.dump(c, f, ensure_ascii=False)
        except Exception:
            pass
        return name


def describe(lat, lon, acc=None, online=True):
    """Best human name for the spot: named place > OpenStreetMap area > coordinates."""
    near = nearest_place(lat, lon)
    if near:
        return f"{near[0]} ({int(near[1])} m)"
    name = reverse(lat, lon) if online and config.get("helpdesk_geo_online", True) else None
    if name:
        return name + (f" (±{acc} m)" if acc and acc > 100 else "")
    return f"{lat:.5f}, {lon:.5f}"
