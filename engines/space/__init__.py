"""Space Monitor link: when will an Earth-observation satellite next image a place?
Orbits from CelesTrak (TLE/OMM, open) propagated with SGP4. A satellite 'covers' a point when the point is within half
its swath of the ground track (Sentinel-2 290 km, Landsat 185 km, Sentinel-1 IW 250 km). Optical passes are only
useful in daylight, so we also report the local solar elevation at the pass."""
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import config
from ingest.http import client, get

SATS = {  # NORAD id: (name, swath km, optical)
    40697: ("Sentinel-2A", 290, True), 42063: ("Sentinel-2B", 290, True), 60989: ("Sentinel-2C", 290, True),
    39634: ("Sentinel-1A", 250, False), 62261: ("Sentinel-1C", 250, False),
    39084: ("Landsat 8", 185, True), 49260: ("Landsat 9", 185, True),
}
CELESTRAK = "https://celestrak.org/NORAD/elements/gp.php"
R_EARTH = 6371.0


def _cache():
    p = Path(config.DATA_DIR) / "space" / "tle.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


MIRROR = "https://tle.ivanstanojevic.me/api/tle/{norad}"   # open TLE API mirroring CelesTrak


def refresh(transport=None):
    out = {}
    with client(transport, timeout=60) as c:
        for norad in SATS:
            try:
                r = get(c, CELESTRAK, params={"CATNR": norad, "FORMAT": "TLE"}, ok=(200, 404))
                lines = [x.strip() for x in r.text.strip().splitlines() if x.strip()]
                if len(lines) >= 3:
                    out[str(norad)] = lines[-2:]
                    continue
            except Exception:  # noqa: BLE001
                pass
            try:
                j = get(c, MIRROR.format(norad=norad), ok=(200, 404)).json()
                if j.get("line1"):
                    out[str(norad)] = [j["line1"], j["line2"]]
            except Exception:  # noqa: BLE001
                continue
    _cache().write_text(json.dumps({"fetched": datetime.now(timezone.utc).isoformat(), "tle": out}))
    return len(out)


def _tles():
    p = _cache()
    if not p.exists():
        refresh()
    return json.loads(p.read_text())["tle"]


def _gmst(jd):
    t = (jd - 2451545.0) / 36525
    return math.radians((280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * t * t) % 360)


def subpoint(sat, when):
    from sgp4.api import jday
    jd, fr = jday(when.year, when.month, when.day, when.hour, when.minute, when.second + when.microsecond / 1e6)
    e, r, _ = sat.sgp4(jd, fr)
    if e:
        return None
    x, y, z = r
    th = _gmst(jd + fr)
    xe, ye = x * math.cos(th) + y * math.sin(th), -x * math.sin(th) + y * math.cos(th)
    lon = math.degrees(math.atan2(ye, xe))
    lat = math.degrees(math.atan2(z, math.hypot(xe, ye)))  # spherical approximation, good enough for coverage windows
    return lat, (lon + 540) % 360 - 180


def _km(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    return R_EARTH * math.acos(max(-1, min(1, math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(math.radians(d - b)))))


def next_passes(lat, lon, hours=96, step_s=20, start=None, sats=None):
    from sgp4.api import Satrec
    from engines.geotruth.sun import sun_position
    start = start or datetime.now(timezone.utc).replace(tzinfo=None)
    tles = _tles()
    out = []
    for norad, (name, swath, optical) in SATS.items():
        if sats and name not in sats or str(norad) not in tles:
            continue
        s = Satrec.twoline2rv(*tles[str(norad)])
        t, best, inside = start, None, False
        end = start + timedelta(hours=hours)
        while t < end:
            sp = subpoint(s, t)
            if sp:
                d = _km(lat, lon, *sp)
                if d <= swath / 2:
                    if not inside or d < best[1]:
                        best = (t, d) if not inside or d < best[1] else best
                    inside = True
                elif inside:
                    el = sun_position(lat, lon, best[0])["elevation"]
                    out.append({"satellite": name, "time": best[0].isoformat(timespec="minutes") + "Z", "offset_km": round(best[1]),
                                "optical": optical, "daylight": el > 5, "sun_elevation": round(el, 1),
                                "useful": (not optical) or el > 5})
                    inside, best = False, None
                    t += timedelta(minutes=20)
                    continue
            t += timedelta(seconds=step_s if inside or (sp and _km(lat, lon, *sp) < 2000) else step_s * 6)
    return sorted(out, key=lambda x: x["time"])
