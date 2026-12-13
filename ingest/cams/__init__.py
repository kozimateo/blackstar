"""Cam Monitor sources: official public cameras only (published by a government agency or its operator for public
viewing). Every URL must be https on the source's official host; nothing behind a login; no private/unsecured cameras.

Sources:
  otcm        OpenTrafficCamMap catalogue (US state DOT feeds), kept only where the URL host is that state's official
              DOT host or its named operator (see OFFICIAL_HOSTS)
  tfl         Transport for London JamCams (Open Government Licence)
  nyc         New York City DOT traffic cameras (webcams.nyctmc.org)
  digitraffic Finland Fintraffic road-weather cameras (CC BY 4.0)
"""
import math
from urllib.parse import urlparse

from core.models import Camera
from ingest.http import client, get

OTCM = "https://raw.githubusercontent.com/AidanWelch/OpenTrafficCamMap/master/cameras/{cc}.json"
OFFICIAL_HOSTS = {  # state -> allowed host suffixes (the DOT's own domain or the operator it names on its 511 site)
    "Alabama": ("algotraffic.com",), "California": ("dot.ca.gov",), "Delaware": ("deldot.gov",),
    "Hawaii": ("goakamai.org", "wowza.com"), "Indiana": ("carsprogram.org", "crc-public-s3.s3.us-west-2.amazonaws.com"),
    "Kentucky": ("trimarc.org",), "Ohio": ("dot.state.oh.us", "trimarc.org"), "Tennessee": ("skyvdn.com",),
    "Washington": ("wsdot.wa.gov", "tripcheck.com"),
}
BBOX = {"US": (18, -170, 72, -60), "GB": (49, -9, 61, 2), "FI": (59, 19, 71, 32)}


def _host_ok(url, allowed):
    u = urlparse(url or "")
    h = (u.hostname or "").lower()
    return u.scheme == "https" and any(h == a or h.endswith("." + a) for a in allowed)


def _in_bbox(lat, lon, cc):
    if lat is None or lon is None or (abs(lat) < 0.01 and abs(lon) < 0.01):
        return False
    s, w, n, e = BBOX.get(cc, (-90, -180, 90, 180))
    return s <= lat <= n and w <= lon <= e


def otcm(transport=None, cc="USA"):
    with client(transport, timeout=120) as c:
        d = get(c, OTCM.format(cc=cc), max_bytes=100_000_000).json()
    out = []
    for state, places in d.items():
        allowed = OFFICIAL_HOSTS.get(state)
        if not allowed:
            continue
        stack = [(state, places)]
        while stack:
            region, x = stack.pop()
            if isinstance(x, dict):
                stack += [(k, v) for k, v in x.items()]
            elif isinstance(x, list):
                for cam in x:
                    if not isinstance(cam, dict) or "url" not in cam:
                        continue
                    url = cam["url"].replace("http://", "https://", 1) if cam["url"].startswith("http://") else cam["url"]
                    if not _host_ok(url, allowed):
                        continue
                    kind = "hls" if cam.get("format") == "M3U8" else "image"
                    out.append({"source": f"otcm-{state.lower()}", "source_id": url, "name": cam.get("description"), "lat": cam.get("latitude"),
                                "lon": cam.get("longitude"), "country": "US", "region": state, "direction": cam.get("direction"),
                                "kind": kind, "url": url, "update_rate_s": 60, "licence": "public (state DOT)",
                                "attribution": f"{state} Department of Transportation"})
    return out


def tfl(transport=None):
    with client(transport, timeout=60) as c:
        d = get(c, "https://api.tfl.gov.uk/Place/Type/JamCam").json()
    out = []
    for p in d:
        props = {x["key"]: x["value"] for x in p.get("additionalProperties", [])}
        if not _host_ok(props.get("imageUrl"), ("jamcams.tfl.gov.uk", "s3-eu-west-1.amazonaws.com")) or "jamcams.tfl.gov.uk" not in props.get("imageUrl", ""):
            continue
        out.append({"source": "tfl", "source_id": p["id"], "name": p.get("commonName"), "lat": p.get("lat"), "lon": p.get("lon"),
                    "country": "GB", "region": "London", "direction": props.get("view"), "kind": "image", "url": props["imageUrl"],
                    "update_rate_s": 300, "licence": "Open Government Licence (TfL)", "attribution": "Powered by TfL Open Data"})
    return out


def nyc(transport=None):
    with client(transport, timeout=60) as c:
        d = get(c, "https://webcams.nyctmc.org/api/cameras").json()
    return [{"source": "nyc", "source_id": x["id"], "name": x.get("name"), "lat": x.get("latitude"), "lon": x.get("longitude"),
             "country": "US", "region": "New York City", "kind": "image", "url": x["imageUrl"], "update_rate_s": 30,
             "licence": "NYC DOT public cameras", "attribution": "NYC Department of Transportation"}
            for x in d if _host_ok(x.get("imageUrl"), ("webcams.nyctmc.org",)) and str(x.get("isOnline")).lower() == "true"]


def digitraffic(transport=None):
    with client(transport, timeout=60, headers={"Accept-Encoding": "gzip", "Digitraffic-User": "suite/cam-monitor"}) as c:
        d = get(c, "https://tie.digitraffic.fi/api/weathercam/v1/stations").json()
    out = []
    for f in d.get("features", []):
        lon, lat = f["geometry"]["coordinates"][:2]
        for pr in f["properties"].get("presets", []):
            if not pr.get("inCollection", True):
                continue
            out.append({"source": "digitraffic", "source_id": pr["id"], "name": f["properties"].get("name"), "lat": lat, "lon": lon,
                        "country": "FI", "region": None, "direction": pr["id"][-2:], "kind": "image",
                        "url": f"https://weathercam.digitraffic.fi/{pr['id']}.jpg", "update_rate_s": 600,
                        "licence": "CC BY 4.0", "attribution": "Fintraffic / digitraffic.fi, CC BY 4.0"})
    return out


SOURCES = {"otcm": otcm, "tfl": tfl, "nyc": nyc, "digitraffic": digitraffic}


def _m(a, b, c, d):
    return math.hypot((a - c) * 111_320, (b - d) * 111_320 * math.cos(math.radians(a)))


def upsert(session, cams):
    """Validate (coordinates, https on official host already checked), dedupe within 15 m, upsert."""
    from collections import defaultdict
    grid = defaultdict(list)
    kept = 0
    for c in cams:
        if not _in_bbox(c.get("lat"), c.get("lon"), c.get("country")):
            continue
        key = (round(c["lat"] / 0.0002), round(c["lon"] / 0.0002), c.get("direction"))
        if any(_m(c["lat"], c["lon"], o["lat"], o["lon"]) < 15 for o in grid[key]):
            continue
        grid[key].append(c)
        row = session.query(Camera).filter_by(source=c["source"], source_id=str(c["source_id"])[:160]).first()
        if row is None:
            row = Camera(source=c["source"], source_id=str(c["source_id"])[:160])
            session.add(row)
        for k in ("name", "lat", "lon", "country", "region", "direction", "kind", "url", "update_rate_s", "licence", "attribution"):
            v = c.get(k)
            lim = {"direction": 40, "region": 80, "licence": 80, "attribution": 200, "country": 2, "kind": 10}.get(k)
            setattr(row, k, v[:lim] if lim and isinstance(v, str) else v)
        kept += 1
        if kept % 2000 == 0:
            session.flush()
    session.flush()
    return kept


def sync(session, only=None, transport=None):
    out = {}
    for name, fn in SOURCES.items():
        if only and name not in only:
            continue
        try:
            out[name] = upsert(session, fn(transport))
            session.commit()
        except Exception as e:  # noqa: BLE001
            session.rollback()
            out[name] = f"failed: {type(e).__name__} {str(e)[:120]}"
    return out
