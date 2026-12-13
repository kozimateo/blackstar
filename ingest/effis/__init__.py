"""EFFIS burnt areas (European Forest Fire Information System, MODIS/Sentinel-2 mapped, ≥ ~30 ha) for W3 Burn-to-Build
and as known-change test cases for Plot Watch. Each polygon keeps its land cover shares (forest before the fire)."""
from datetime import date

from core.archive import archive_bytes
from core.models import BurnArea
from ingest.http import client, get

WFS = "https://maps.effis.emergency.copernicus.eu/effis"
BBOX = {"GR": (34.5, 19.0, 42.0, 30.0), "CY": (34.4, 32.0, 35.8, 34.8)}
CC = {"EL": "GR", "CY": "CY"}


def load_year(session, year, countries=("GR", "CY"), min_ha=0, transport=None):
    from shapely.geometry import shape
    n = 0
    with client(transport, timeout=300) as c:
        for cc in countries:
            s, w, nth, e = BBOX[cc]
            url = f"{WFS}?service=WFS&version=1.1.0&request=GetFeature&typename=ms:modis.ba.poly.{year}&bbox={s},{w},{nth},{e},EPSG:4326&outputFormat=geojson"
            r = get(c, url, max_bytes=300_000_000)
            doc = archive_bytes(session, r.content, url=url, source="effis", content_type="application/geo+json")
            for f in r.json().get("features", []):
                p = f["properties"]
                if CC.get(p.get("COUNTRY")) != cc or float(p.get("AREA_HA") or 0) < min_ha:
                    continue
                key = f"effis:{year}:{p['id']}"
                old = session.query(BurnArea).filter_by(source_key=key).first()
                if old:
                    if p.get("FINALDATE") and "final_date" not in (old.sat or {}):
                        old.sat = {**(old.sat or {}), "final_date": p["FINALDATE"][:10]}
                    continue
                g = shape(f["geometry"])
                pt = g.representative_point()
                forest = sum(float(p.get(k) or 0) for k in ("BROADLEA", "CONIFER", "MIXED", "SCLEROPH", "TRANSIT"))
                session.add(BurnArea(source_key=key, country=cc, fire_date=date.fromisoformat(p["FIREDATE"][:10]) if p.get("FIREDATE") else None,
                                     area_ha=float(p.get("AREA_HA") or 0), lat=pt.y, lon=pt.x, geom_wkt=g.wkt,
                                     place=", ".join(x for x in (p.get("COMMUNE"), p.get("PROVINCE")) if x),
                                     sat={"forest_share_pct": round(forest, 1), "artificial_pct": float(p.get("ARTIFSURF") or 0),
                                          "natura2000_pct": float(p.get("PERCNA2K") or 0), "doc": doc.id,
                                          "final_date": (p.get("FINALDATE") or "")[:10] or None}))
                n += 1
            session.flush()
    return n
