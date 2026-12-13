"""S01 land-use check: yearly NDVI profile per parcel (one clear pass per season, read once for the whole area and
summarised per parcel), plus ESA WorldCover 2021 class. A 'permanent grassland' parcel with NDVI below 0.2 in every
season is bare, built or paved, not pasture."""
import logging
from datetime import date

from shapely import wkt
from shapely.geometry import box

from engines import sat

log = logging.getLogger("engines.sat.landuse")
SEASONS = [((3, 15), (5, 15)), ((5, 16), (7, 15)), ((7, 16), (9, 15)), ((9, 16), (11, 15))]


def profile_area(session, parcels, year):
    """Fill Parcel.sat = {"ndvi_by_season": [...], "seasons_clear": n} for parcels in one area."""
    geoms = [wkt.loads(p.geom_wkt) for p in parcels]
    minx = min(g.bounds[0] for g in geoms)
    miny = min(g.bounds[1] for g in geoms)
    maxx = max(g.bounds[2] for g in geoms)
    maxy = max(g.bounds[3] for g in geoms)
    area = box(minx, miny, maxx, maxy)
    c = area.centroid
    prof = {i: [] for i in range(len(parcels))}
    used = []
    for (m0, d0), (m1, d1) in SEASONS:
        items = sat.scenes(c.x, c.y, date(year, m0, d0), date(year, m1, d1), max_cloud=30)
        got = sat.clear_scenes(None, None, items, 1, min_clear=0.8, geom=area)
        if not got:
            for i in prof:
                prof[i].append(None)
            continue
        sc, b, ix = got[0]
        used.append(str(sc["date"]))
        z = sat.zonal(b, ix, geoms, "ndvi")
        for i in prof:
            v, n = z.get(i, (None, 0))
            prof[i].append(round(v, 3) if v is not None and n >= 3 else None)
    for i, p in enumerate(parcels):
        vals = [v for v in prof[i] if v is not None]
        p.sat = {**(p.sat or {}), "year": year, "ndvi_by_season": prof[i], "seasons_clear": len(vals), "scenes": used,
                 "ndvi_max": max(vals) if vals else None}
    session.flush()
    return len(used)


def worldcover_class(p, transport=None):
    """ESA WorldCover 2021 v200 majority class inside the parcel (10=tree, 30=grass, 40=crop, 50=built-up, 60=bare)."""
    import numpy as np
    from engines.sat.cog import read_polygon
    g = wkt.loads(p.geom_wkt)
    lat0 = int(np.floor(p.lat / 3) * 3)
    lon0 = int(np.floor(p.lon / 3) * 3)
    tile = f"{'N' if lat0 >= 0 else 'S'}{abs(lat0):02d}{'E' if lon0 >= 0 else 'W'}{abs(lon0):03d}"
    url = f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
    a, _ = read_polygon(url, g, pad_m=0)
    vals = a.compressed().astype(int)
    vals = vals[vals > 0]
    if not len(vals):
        return None
    cls, cnt = np.unique(vals, return_counts=True)
    return int(cls[cnt.argmax()])
