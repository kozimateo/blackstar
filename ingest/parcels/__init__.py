"""Open agricultural parcel maps (declared crop / land use per parcel, as published; no farmer names):
Netherlands (PDOK BRP gewaspercelen, yearly), France (IGN RPG via data.geopf.fr). Austria (INVEKOS) next.
Used for S01 (land isn't what was claimed). Greece is added when OPEKEPE publishes its parcels."""
import hashlib

from core.archive import archive_bytes
from core.models import Parcel
from ingest.http import client, get

NL = "https://service.pdok.nl/rvo/brpgewaspercelen/wfs/v1_0"
FR = "https://data.geopf.fr/wfs/ows"
# NL gewascodes for permanent grassland; FR RPG CODE_CULTU for permanent meadows
PERMANENT_GRASS_NL = {265, 331, 332, 336, 383}
PERMANENT_GRASS_FR = {"PPH", "PRL", "SPH", "SPL"}


def use_class(country, code, label):
    lab = (label or "").lower()
    if (country == "NL" and code in PERMANENT_GRASS_NL) or (country == "FR" and code in PERMANENT_GRASS_FR) or "blijvend" in lab:
        return "permanent_grassland"
    if "grasland" in lab or "prairie" in lab:
        return "grassland"
    if any(w in lab for w in ("boom", "fruit", "verger", "vigne", "olive")):
        return "permanent_crop"
    return "arable"


def load_nl(session, bbox, year=None, limit=5000, transport=None):
    """bbox = (minlon, minlat, maxlon, maxlat). Only parcels in the Grasland category (S01 checks grassland claims)."""
    from shapely.geometry import shape
    params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": "brpgewaspercelen:BrpGewas",
              "outputFormat": "application/json", "srsName": "EPSG:4326", "count": limit,
              "bbox": f"{bbox[1]},{bbox[0]},{bbox[3]},{bbox[2]},urn:ogc:def:crs:EPSG::4326"}
    with client(transport, timeout=180) as c:
        r = get(c, NL, params=params, max_bytes=200_000_000)
    doc = archive_bytes(session, r.content, url=f"{NL}?bbox={bbox}", source="pdok_brp", content_type="application/json")
    n = 0
    for f in r.json().get("features", []):
        p = f["properties"]
        if p.get("category") != "Grasland" or (year and p.get("jaar") != year):
            continue
        g = shape(f["geometry"])
        key = "nl-brp:" + hashlib.sha1(f"{f['id']}:{p.get('jaar')}".encode()).hexdigest()[:24]
        if session.query(Parcel.id).filter_by(source_key=key).first():
            continue
        c = g.representative_point()
        session.add(Parcel(source_key=key, geom_wkt=g.wkt, lat=c.y, lon=c.x, area_ha=_area_ha(g), country="NL", year=p.get("jaar"),
                           claimed_use=p.get("gewas"), use_class=use_class("NL", p.get("gewascode"), p.get("gewas")), source="pdok_brp"))
        n += 1
    session.flush()
    return {"parcels": n, "doc": doc.id}


def _area_ha(g):
    from pyproj import Geod
    return round(abs(Geod(ellps="WGS84").geometry_area_perimeter(g)[0]) / 10000, 3)
