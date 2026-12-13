"""W4 Ground Watch inputs.

EGMS (European Ground Motion Service, Copernicus; free, download needs an EU Login): Kozi downloads the Ortho Level 3
vertical CSV tiles for the areas he wants into data/egms/. We read them here; nothing is fetched behind a login.
Assets come from OpenStreetMap (Overpass API): bridges, dams, tunnels, hospitals, schools, large buildings."""
import csv
import io
import logging
import statistics
from datetime import datetime
from pathlib import Path

from core import config
from core.models import GroundPoint
from ingest.http import client

log = logging.getLogger("ingest.egms")
OVERPASS = "https://overpass-api.de/api/interpreter"
ASSET_QUERY = """[out:json][timeout:120];
(
  way["bridge"="yes"]["highway"~"motorway|trunk|primary|secondary"]({s},{w},{n},{e});
  way["bridge"="yes"]["railway"]({s},{w},{n},{e});
  way["waterway"="dam"]({s},{w},{n},{e});
  way["man_made"="dyke"]({s},{w},{n},{e});
  way["tunnel"="yes"]["highway"~"motorway|trunk|primary"]({s},{w},{n},{e});
  way["amenity"~"hospital|school"]({s},{w},{n},{e});
);
out tags center geom;"""


def assets(bbox, transport=None):
    s, w, n, e = bbox
    with client(transport, timeout=180) as c:
        r = c.post(OVERPASS, data={"data": ASSET_QUERY.format(s=s, w=w, n=n, e=e)})
    if r.status_code != 200:
        raise IOError(f"overpass HTTP {r.status_code}")
    out = []
    for el in r.json().get("elements", []):
        t = el.get("tags", {})
        kind = ("bridge" if t.get("bridge") == "yes" else "dam" if t.get("waterway") == "dam" or t.get("man_made") == "dyke"
                else "tunnel" if t.get("tunnel") == "yes" else t.get("amenity") or "building")
        geom = [(p["lon"], p["lat"]) for p in el.get("geometry") or []]
        out.append({"key": f"osm:{el['type']}/{el['id']}", "name": t.get("name") or t.get("ref") or kind, "kind": kind, "geom": geom,
                    "center": (el.get("center") or {}).get("lon"), "center_lat": (el.get("center") or {}).get("lat")})
    return out


def read_egms_csv(data):
    """EGMS L3 ortho CSV -> list of {lon, lat, v (mm/yr), ts: [(date, mm), ...]}."""
    rows = csv.DictReader(io.StringIO(data.decode("utf-8", "replace")))
    out = []
    datecols = None
    for r in rows:
        if datecols is None:
            datecols = [k for k in r if len(k) == 8 and k.isdigit()]
        try:
            lon, lat = float(r.get("longitude") or r.get("lon")), float(r.get("latitude") or r.get("lat"))
        except (TypeError, ValueError):
            continue
        ts = [(datetime.strptime(k, "%Y%m%d").date(), float(r[k])) for k in datecols if r.get(k) not in (None, "")]
        out.append({"lon": lon, "lat": lat, "v": float(r.get("mean_velocity") or 0), "ts": ts})
    return out


def _accel(ts):
    """Velocity in the second half minus the first half (mm/yr): > 0 means sinking/rising faster lately."""
    if len(ts) < 20:
        return None
    half = len(ts) // 2

    def slope(part):
        x = [(d - part[0][0]).days / 365.25 for d, _ in part]
        y = [v for _, v in part]
        mx, my = statistics.mean(x), statistics.mean(y)
        den = sum((a - mx) ** 2 for a in x) or 1
        return sum((a - mx) * (b - my) for a, b in zip(x, y)) / den
    return slope(ts[half:]) - slope(ts[:half])


def aggregate(session, points, asset_list, near_m=30, ring=(200, 800)):
    """One GroundPoint row per asset with points on it: median velocity, background ring, acceleration, spread."""
    from pyproj import Transformer
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import transform
    from shapely.strtree import STRtree
    to_m = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True).transform
    pts = [transform(to_m, Point(p["lon"], p["lat"])) for p in points]
    tree = STRtree(pts)
    n = 0
    for a in asset_list:
        if len(a["geom"]) < 2:
            continue
        g = Polygon(a["geom"]) if a["geom"][0] == a["geom"][-1] and len(a["geom"]) >= 4 else LineString(a["geom"])
        gm = transform(to_m, g)
        on = [i for i in tree.query(gm.buffer(near_m), predicate="intersects")]
        if len(on) < 3:
            continue
        around = [i for i in tree.query(gm.buffer(ring[1]), predicate="intersects") if gm.distance(pts[i]) >= ring[0]]
        vs = [points[i]["v"] for i in on]
        acc = [x for x in (_accel(points[i]["ts"]) for i in on) if x is not None]
        bg = statistics.median([points[i]["v"] for i in around]) if len(around) >= 5 else None
        c = g.centroid
        row = session.query(GroundPoint).filter_by(asset_key=a["key"]).first() or GroundPoint(asset_key=a["key"])
        row.asset_name, row.asset_kind, row.lat, row.lon, row.n_points = a["name"], a["kind"], c.y, c.x, len(on)
        row.velocity_mm_yr = round(statistics.median(vs), 2)
        row.accel = round(statistics.median(acc), 2) if acc else None
        row.period = "egms"
        row.source_doc_id = None
        spread = (max(vs) - min(vs)) if len(vs) >= 4 else 0
        session.add(row)
        session.flush()
        _EXTRA[a["key"]] = {"background": bg, "spread": round(spread, 2), "p10": round(sorted(vs)[len(vs) // 10], 2),
                            "p90": round(sorted(vs)[len(vs) * 9 // 10], 2)}
        n += 1
    _save_extra()
    return n


_EXTRA = {}


def _extra_path():
    return Path(config.DATA_DIR) / "egms" / "asset_stats.json"


def _save_extra():
    import json
    p = _extra_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(p.read_text()) if p.exists() else {}
    old.update(_EXTRA)
    p.write_text(json.dumps(old))


def extra():
    import json
    p = _extra_path()
    return json.loads(p.read_text()) if p.exists() else {}


def load_dir(session, bbox=None, transport=None):
    """Read every EGMS CSV in data/egms/, fetch OSM assets over their extent, aggregate."""
    d = Path(config.DATA_DIR) / "egms"
    files = sorted(d.glob("*.csv")) if d.exists() else []
    if not files:
        log.info("egms skipped: no CSV files in %s (download from egms.land.copernicus.eu with your EU Login)", d)
        return 0
    pts = []
    for f in files:
        pts += read_egms_csv(f.read_bytes())
    if not pts:
        return 0
    bbox = bbox or (min(p["lat"] for p in pts), min(p["lon"] for p in pts), max(p["lat"] for p in pts), max(p["lon"] for p in pts))
    return aggregate(session, pts, assets(bbox, transport))
