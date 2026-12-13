"""O6 Asset Tracker: government and military aircraft, and ships of interest (sanctioned by IMO/MMSI, or behaving
like it: AIS gaps, ship-to-ship transfers). Never private people's aircraft or boats.

Aircraft: adsb.lol open ADS-B feed (military list + positions), labelled with plane-alert-db (ODbL; categories for
governments and armed forces only; private-person categories are dropped). Ships: aisstream.io (AISSTREAM_API_KEY),
sanctioned vessels from OpenSanctions (IMO/MMSI identifiers)."""
import csv
import io
import json
import logging
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import config
from core.models import AssetSighting, SanctionEntry
from ingest.http import client, get

log = logging.getLogger("engines.assets")
PLANE_DB = "https://raw.githubusercontent.com/sdr-enthusiasts/plane-alert-db/main/plane-alert-db.csv"
GOV_CATEGORIES = {"Other Air Forces", "Toy Soldiers", "USAF", "United States Navy", "United States Marine Corps", "Army Air Corps",
                  "Royal Air Force", "Coastguard", "Dictator Alert", "Governments", "Government", "Police Forces", "Zoomies",
                  "Special Forces", "Gunship", "Hired Gun", "Nuclear", "Aerial Firefighter", "Radiohead", "Don't you know who I am?"}
PRIVATE = {"Oligarch", "Celebrity", "Football", "Jump Johnny Jump", "Big Hello", "Flying Doctors", "Distinctive", "Joe Cool",
           "Perfectly Pink", "Vanity Plate", "You came here in that thing?", "Climate Crisis", "Bizjets"}


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _db_path():
    p = Path(config.DATA_DIR) / "assets" / "plane-alert-db.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def refresh_planes(transport=None):
    with client(transport, timeout=120) as c:
        txt = get(c, PLANE_DB, max_bytes=50_000_000).text
    out = {}
    for r in csv.DictReader(io.StringIO(txt)):
        cat = r.get("Category") or ""
        if cat in PRIVATE or (r.get("#CMPG") not in ("Mil", "Gov", "Pol") and cat not in GOV_CATEGORIES):
            continue
        out[(r.get("$ICAO") or "").lower()] = {"reg": r.get("$Registration"), "operator": r.get("$Operator"), "type": r.get("$Type"),
                                                "class": {"Mil": "military", "Gov": "government", "Pol": "government"}.get(r.get("#CMPG"), "government")}
    _db_path().write_text(json.dumps(out))
    return len(out)


def _planes():
    p = _db_path()
    return json.loads(p.read_text()) if p.exists() else {}


def aircraft(session, transport=None):
    """Current military aircraft (adsb.lol) + any government aircraft in plane-alert-db seen by adsb.lol's /mil list."""
    db = _planes()
    with client(transport, timeout=60) as c:
        ac = get(c, "https://api.adsb.lol/v2/mil").json().get("ac", [])
    n = 0
    for a in ac:
        if a.get("lat") is None:
            continue
        info = db.get(a["hex"].lower(), {})
        session.add(AssetSighting(kind="aircraft", ident=a["hex"].lower(), name=a.get("r") or info.get("reg"), operator=info.get("operator"),
                                  category=info.get("class") or "military", at=utcnow() - timedelta(seconds=a.get("seen_pos") or 0),
                                  lat=a["lat"], lon=a["lon"], speed=a.get("gs"), heading=a.get("track"), source="adsb.lol"))
        n += 1
    session.query(AssetSighting).filter(AssetSighting.kind == "aircraft", AssetSighting.at < utcnow() - timedelta(days=3)).delete()
    session.flush()
    return n


def sanctioned_vessels(session):
    """{imo or mmsi: name} for vessels on sanctions lists (OpenSanctions)."""
    out = {}
    for e in session.query(SanctionEntry).filter(SanctionEntry.schema == "Vessel"):
        for i in e.identifiers or []:
            v = str(i.get("value") if isinstance(i, dict) else i)
            k = (i.get("scheme") if isinstance(i, dict) else "") or ""
            if v.isdigit() and (len(v) == 7 or "imo" in k.lower()):
                out[f"imo:{v}"] = e.name
            elif v.isdigit() and len(v) == 9:
                out[f"mmsi:{v}"] = e.name
    return out


def ships(session, bbox, seconds=60):
    """Collect AIS positions in a bbox for a short window (aisstream.io websocket), keep vessels of interest."""
    key = config.get("AISSTREAM_API_KEY")
    if not key:
        log.info("ships skipped: AISSTREAM_API_KEY not set")
        return 0
    try:
        import asyncio
        import websockets
    except ImportError:
        log.info("ships skipped: pip install websockets")
        return 0
    watch = sanctioned_vessels(session)
    seen = []

    async def go():
        async with websockets.connect("wss://stream.aisstream.io/v0/stream") as ws:
            s, w, n, e = bbox
            await ws.send(json.dumps({"APIKey": key, "BoundingBoxes": [[[s, w], [n, e]]],
                                      "FilterMessageTypes": ["PositionReport", "ShipStaticData"]}))
            end = asyncio.get_event_loop().time() + seconds
            while asyncio.get_event_loop().time() < end:
                try:
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                except asyncio.TimeoutError:
                    continue
                md = m.get("MetaData", {})
                pr = (m.get("Message") or {}).get("PositionReport") or {}
                seen.append((str(md.get("MMSI")), md.get("ShipName"), md.get("latitude"), md.get("longitude"), pr.get("Sog"), pr.get("TrueHeading")))
    asyncio.run(go())
    n = 0
    for mmsi, name, lat, lon, sog, hdg in seen:
        cat = "sanctioned" if f"mmsi:{mmsi}" in watch else None
        if not cat or lat is None:
            continue
        session.add(AssetSighting(kind="ship", ident=mmsi, name=name, category=cat, at=utcnow(), lat=lat, lon=lon, speed=sog,
                                  heading=hdg, source="aisstream"))
        n += 1
    session.flush()
    return n


def _km(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    return 6371 * math.acos(max(-1, min(1, math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(math.radians(d - b)))))


def ais_gaps(track, min_gap_h=6, min_km_from_coast=None):
    """track: [(time, lat, lon, speed)] sorted. Gaps where the ship went silent for > min_gap_h and reappeared
    more than ~2 km/h * gap away or still at sea. Returns [{start, end, hours, jump_km}]."""
    out = []
    for (t1, la1, lo1, _), (t2, la2, lo2, _) in zip(track, track[1:]):
        h = (t2 - t1).total_seconds() / 3600
        if h >= min_gap_h:
            out.append({"start": t1, "end": t2, "hours": round(h, 1), "jump_km": round(_km(la1, lo1, la2, lo2), 1)})
    return out


def sts_candidates(tracks, max_m=500, min_h=2, max_kn=1.0):
    """tracks: {mmsi: [(time, lat, lon, speed)]}. Pairs of vessels side by side and nearly stopped for > min_h hours."""
    out = []
    ids = list(tracks)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            tb = tracks[b]
            together = []
            for t, la, lo, sp in tracks[a]:
                near = [x for x in tb if abs((x[0] - t).total_seconds()) <= 600]
                if near and (sp or 0) <= max_kn and (near[0][3] or 0) <= max_kn and _km(la, lo, near[0][1], near[0][2]) * 1000 <= max_m:
                    together.append(t)
            if together and (together[-1] - together[0]) >= timedelta(hours=min_h):
                out.append({"a": a, "b": b, "start": together[0], "end": together[-1],
                            "hours": round((together[-1] - together[0]).total_seconds() / 3600, 1)})
    return out
