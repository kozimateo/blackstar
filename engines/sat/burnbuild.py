"""W3 Burn-to-Build: watch every burnt polygon for 10 years for new buildings/roads (cleared or built ground) compared
with the first summer after the fire, and for vegetation recovery. Big burns are sampled with up to 25 squares."""
import logging
import random
from datetime import date, timedelta

from shapely import wkt
from shapely.geometry import box

from engines import sat

log = logging.getLogger("engines.sat.burnbuild")
SQUARE_M = 600


def _squares(g, n=25, seed=1):
    from pyproj import Transformer
    from shapely.ops import transform
    to_m = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform
    to_d = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True).transform
    gm = transform(to_m, g)
    if gm.area <= (SQUARE_M * 4) ** 2:
        return [g]
    rnd = random.Random(seed)
    x0, y0, x1, y1 = gm.bounds
    out, tries = [], 0
    while len(out) < n and tries < n * 40:
        tries += 1
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        sq = box(x - SQUARE_M / 2, y - SQUARE_M / 2, x + SQUARE_M / 2, y + SQUARE_M / 2)
        if gm.contains(sq.centroid) and gm.intersection(sq).area > 0.6 * sq.area:
            out.append(transform(to_d, sq.intersection(gm)))
    return out


def _summer(geom, year):
    c = geom.centroid
    items = sat.scenes(c.x, c.y, date(year, 6, 1), date(year, 9, 15), max_cloud=30)
    got = sat.clear_scenes(None, None, items, 2, min_clear=0.8, geom=geom)
    return sat.composite([x[2] for x in got]) if got else None


def check(b, today=None):
    """Returns {"squares": n, "built_ha": x, "regrowth": share, "years": [...]} for one BurnArea."""
    today = today or date.today()
    if not b.fire_date or b.fire_date.year < 2017:
        return {"skipped": "before Sentinel-2"}
    post_year = b.fire_date.year + 1 if b.fire_date.month >= 6 else b.fire_date.year
    latest = today.year if today.month >= 10 else today.year - 1
    if latest <= post_year:
        return {"skipped": "too recent"}
    built_px, valid, regrow = 0, 0, []
    for sq in _squares(wkt.loads(b.geom_wkt)):
        pre = _summer(sq, b.fire_date.year - 1)
        post = _summer(sq, post_year)
        now = _summer(sq, latest)
        if post is None or now is None:
            continue
        ch = sat.change(post, now)
        built_px += ch["built_up"]["pixels"]
        valid += ch["_valid_pixels"]
        if pre is not None:
            import numpy as np
            with np.errstate(invalid="ignore"):
                regrow.append(float(np.nanmean(now["ndvi"])) / max(0.05, float(np.nanmean(pre["ndvi"]))))
    return {"checked": str(today), "post_year": post_year, "latest_year": latest, "built_ha": round(built_px * sat.PIXEL_M2 / 10000, 2),
            "valid_ha": round(valid * sat.PIXEL_M2 / 10000, 1), "regrowth": round(sum(regrow) / len(regrow), 2) if regrow else None}


def run(session, limit=20, min_ha=30):
    from core.models import BurnArea
    q = session.query(BurnArea).filter(BurnArea.area_ha >= min_ha).order_by(BurnArea.fire_date.desc())
    done = 0
    for b in q:
        s = b.sat or {}
        if s.get("w3", {}).get("checked") and (date.today() - date.fromisoformat(s["w3"]["checked"])).days < 180:
            continue
        try:
            res = check(b)
        except Exception as e:  # noqa: BLE001
            res = {"error": str(e)[:200], "checked": str(date.today())}
        b.sat = {**s, "w3": res}
        session.flush()
        done += 1
        if done >= limit:
            break
    return done


__all__ = ["timedelta"]
