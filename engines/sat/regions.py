"""NUTS regions (Eurostat GISCO, 1:1M) for G04: is a project point inside the region it was funded for, or at sea?"""
import json
from functools import lru_cache
from pathlib import Path

from core import config
from ingest.http import client, get

URL = "https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/NUTS_RG_01M_2021_4326_LEVL_{lvl}.geojson"


def _path(lvl):
    return Path(config.DATA_DIR) / "gis" / f"nuts{lvl}_2021_01m.geojson"


def fetch(lvl=2, transport=None):
    p = _path(lvl)
    p.parent.mkdir(parents=True, exist_ok=True)
    with client(transport, timeout=300) as c:
        p.write_bytes(get(c, URL.format(lvl=lvl), max_bytes=400_000_000).content)
    _load.cache_clear()
    return p


@lru_cache(maxsize=4)
def _load(lvl=2):
    from shapely.geometry import shape
    from shapely.strtree import STRtree
    p = _path(lvl)
    if not p.exists():
        return None
    feats = json.loads(p.read_text())["features"]
    geoms = [shape(f["geometry"]) for f in feats]
    ids = [f["properties"]["NUTS_ID"] for f in feats]
    return STRtree(geoms), geoms, ids


def region_check(lon, lat, nuts2):
    """{"problem": None | "at sea (x km from land)" | "outside its region (in XX12)"}; None if regions aren't loaded."""
    from pyproj import Geod
    from shapely.geometry import Point
    data = _load(2)
    if data is None:
        return None
    tree, geoms, ids = data
    pt = Point(lon, lat)
    hits = [ids[i] for i in tree.query(pt, predicate="intersects")]
    if nuts2 in hits:
        return {"problem": None, "in": nuts2}
    if hits:
        # tolerance: < 2 km from its own region counts as fine (coarse borders)
        own = [geoms[i] for i, x in enumerate(ids) if x == nuts2]
        if own:
            near = own[0].boundary.interpolate(own[0].boundary.project(pt))
            km = Geod(ellps="WGS84").inv(lon, lat, near.x, near.y)[2] / 1000
            if km < 2:
                return {"problem": None, "in": hits[0], "km_from_own": round(km, 1)}
        return {"problem": f"outside its region (in {hits[0]})", "in": hits[0]}
    i = tree.nearest(pt)
    near = geoms[i].boundary.interpolate(geoms[i].boundary.project(pt))
    km = Geod(ellps="WGS84").inv(lon, lat, near.x, near.y)[2] / 1000
    return {"problem": f"at sea ({km:.1f} km from land)" if km >= 1 else None, "km_from_land": round(km, 2)}
