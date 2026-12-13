"""O9 Place Time Machine: click any point and see everything public about that place.

Satellite history (Sentinel-2 scenes over the point, a true-colour crop on demand), night lights (NASA Black Marble
via GIBS tiles on the page), building footprints, permits, public projects and their money, ground movement points,
burn areas, satellite passes, public cameras nearby, disruptions and disasters nearby, methane plumes, citizen-check
tasks and promises made for the place. Everything is shown with its source; nothing about private people."""
import math
from datetime import date, timedelta
from pathlib import Path

from core import config


def _box(lat, lon, m):
    dlat = m / 111_320
    dlon = m / (111_320 * max(0.2, math.cos(math.radians(lat))))
    return lat - dlat, lat + dlat, lon - dlon, lon + dlon


def _dist(a, b, c, d):
    return math.hypot((a - c) * 111_320, (b - d) * 111_320 * math.cos(math.radians(a)))


def _near(session, model, lat, lon, m, limit=50, extra=None):
    s, n, w, e = _box(lat, lon, m)
    q = session.query(model).filter(model.lat.between(s, n), model.lon.between(w, e))
    if extra is not None:
        q = q.filter(extra)
    rows = [(r, _dist(lat, lon, r.lat, r.lon)) for r in q.limit(limit * 4)]
    return sorted([x for x in rows if x[1] <= m], key=lambda x: x[1])[:limit]


def everything(session, lat, lon):
    from core.models import (BurnArea, Camera, CitizenTask, DisruptionEvent, Footprint, GroundPoint, Permit, Plume, ProjectSite, Promise)
    out = {"lat": round(lat, 5), "lon": round(lon, 5)}
    out["projects"] = [{"id": p.id, "name": p.name, "funded_eur": p.funded_amount, "start": str(p.start_date) if p.start_date else None,
                        "end": str(p.end_date) if p.end_date else None, "fund": p.fund, "distance_m": round(d), "url": p.url}
                       for p, d in _near(session, ProjectSite, lat, lon, 1000)]
    out["permits"] = [{"kind": p.kind, "issued": str(p.issued) if p.issued else None, "distance_m": round(d)} for p, d in _near(session, Permit, lat, lon, 300)]
    out["footprints"] = [{"first_seen": str(f.first_seen) if f.first_seen else None, "distance_m": round(d)} for f, d in _near(session, Footprint, lat, lon, 300)]
    out["ground_movement"] = [{"asset": g.asset_kind, "distance_m": round(d), "velocity_mm_yr": g.velocity_mm_yr}
                              for g, d in _near(session, GroundPoint, lat, lon, 500)]
    out["burn_areas"] = [{"fire_date": str(b.fire_date) if b.fire_date else None, "distance_m": round(d)} for b, d in _near(session, BurnArea, lat, lon, 3000)]
    out["cameras"] = [{"id": c.id, "source": c.source, "status": c.status, "distance_m": round(d)} for c, d in _near(session, Camera, lat, lon, 5000, 12)]
    since = date.today() - timedelta(days=730)
    out["events"] = [{"type": e.type, "title": e.title, "start": str(e.start)[:10] if e.start else None, "severity": e.severity, "distance_m": round(d)}
                     for e, d in _near(session, DisruptionEvent, lat, lon, 25000, 40) if not e.start or e.start.date() >= since]
    out["plumes"] = [{"gas": p.gas, "kg_h": p.rate_kg_h, "at": str(p.at)[:10], "operator": p.operator, "distance_m": round(d)} for p, d in _near(session, Plume, lat, lon, 3000)]
    out["citizen_tasks"] = [{"id": t.id, "name": t.name, "status": t.status, "label": t.label, "distance_m": round(d)} for t, d in _near(session, CitizenTask, lat, lon, 1000)]
    out["promises"] = [{"what": p.what, "status": p.status, "said": str(p.said), "url": p.url, "distance_m": round(d)} for p, d in _near(session, Promise, lat, lon, 2000)]
    try:
        from engines import space
        out["next_passes"] = space.next_passes(lat, lon, hours=72)[:6]
    except Exception:  # noqa: BLE001
        out["next_passes"] = []
    return out


def history(lat, lon, years=6, max_cloud=15):
    """Sentinel-2 scenes over the point: the clearest one per quarter for the last `years` years."""
    from engines import sat
    items = sat.scenes(lon, lat, (date.today() - timedelta(days=365 * years)).isoformat(), date.today().isoformat(), max_cloud=max_cloud, limit=250)
    best = {}
    for it in items:
        k = (it["date"].year, (it["date"].month - 1) // 3)
        if k not in best or (it["cloud"] or 100) < (best[k]["cloud"] or 100):
            best[k] = it
    return [{"id": v["id"], "date": str(v["date"]), "cloud": v["cloud"]} for _, v in sorted(best.items())]


def cached(lat, lon, scene_id):
    p = Path(config.DATA_DIR) / "placetm" / f"{scene_id}_{lat:.4f}_{lon:.4f}.png"
    return p.read_bytes() if p.exists() else None


def crop(lat, lon, scene_id, half_m=600):
    """True-colour PNG crop (1.2 km) of one scene around the point, cached on disk."""
    from engines import sat
    d = Path(config.DATA_DIR) / "placetm"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{scene_id}_{lat:.4f}_{lon:.4f}.png"
    if p.exists():
        return p.read_bytes()
    day = scene_id.split("_")[2] if scene_id.count("_") >= 2 else None
    when = date(int(day[:4]), int(day[4:6]), int(day[6:8])) if day and day[:8].isdigit() else None
    items = sat.scenes(lon, lat, str(when - timedelta(days=1)), str(when + timedelta(days=1)), max_cloud=100) if when else []
    sc = next((s for s in items if s["id"] == scene_id), None) or next((s for s in items if s["date"] == when), None)  # same pass, neighbour tile
    if sc is None:
        raise ValueError("scene not found")
    b = sat.read_scene(sc, lon=lon, lat=lat, half_m=half_m)
    sat.thumbnail(b, p)
    return p.read_bytes()
