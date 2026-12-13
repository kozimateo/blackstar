"""Disruptions layer: everything normalised to one event format (type, severity, geometry, start/end, source).

Sources: USGS earthquakes, GDACS disasters, Meteoalarm (EU weather warnings, CAP), US NWS alerts, NASA FIRMS fires
(FIRMS_MAP_KEY), Greek power cuts (HEDNO/ΔΕΔΔΗΕ scheduled outages), GTFS-realtime service alerts (GTFS_RT_FEEDS),
and camera events from E5. Water-cut announcements (EYDAP, EYATH) are loaded by JavaScript on their sites: pending."""
import csv
import io
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import config
from core.models import DisruptionEvent
from ingest.http import client, get

log = logging.getLogger("ingest.disruptions")
SEV = {"minor": "minor", "moderate": "moderate", "severe": "severe", "extreme": "extreme", "unknown": None,
       "green": "minor", "orange": "severe", "red": "extreme", "yellow": "moderate"}


def _utc(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d
    except ValueError:
        return None


def upsert(session, ev):
    row = session.query(DisruptionEvent).filter_by(source_key=ev["source_key"]).first() or DisruptionEvent(source_key=ev["source_key"])
    for k, v in ev.items():
        setattr(row, k, v)
    row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    session.add(row)
    return row


def usgs(session, transport=None):
    with client(transport, timeout=60) as c:
        d = get(c, "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson").json()
    n = 0
    for f in d.get("features", []):
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"][:2]
        mag = p.get("mag") or 0
        t = datetime.fromtimestamp(p["time"] / 1000, timezone.utc).replace(tzinfo=None)
        upsert(session, {"source_key": f"usgs:{f['id']}", "type": "earthquake", "subtype": p.get("type"),
                         "severity": "extreme" if mag >= 7 else "severe" if mag >= 6 else "moderate" if mag >= 4.5 else "minor",
                         "title": f"M{mag:.1f} earthquake, {p.get('place')}", "lat": lat, "lon": lon, "geometry": f["geometry"],
                         "start": t, "end": t, "source": "usgs", "url": p.get("url")})
        n += 1
    session.flush()
    return n


def gdacs(session, transport=None):
    with client(transport, timeout=60) as c:
        d = get(c, "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH",
                params={"eventlist": "EQ;TC;FL;VO;DR;WF", "alertlevel": "Orange;Red",
                        "fromDate": (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y-%m-%d"),
                        "toDate": datetime.now(timezone.utc).strftime("%Y-%m-%d")}).json()
    n = 0
    for f in d.get("features", []):
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"][:2]
        upsert(session, {"source_key": f"gdacs:{p.get('eventtype')}:{p.get('eventid')}:{p.get('episodeid')}", "type": "disaster",
                         "subtype": p.get("eventtype"), "severity": SEV.get((p.get("alertlevel") or "").lower()),
                         "title": p.get("name") or p.get("description"), "description": p.get("description"), "lat": lat, "lon": lon,
                         "start": _utc(p.get("fromdate")), "end": _utc(p.get("todate")), "country": (p.get("iso3") or "")[:2] or None,
                         "source": "gdacs", "url": (p.get("url") or {}).get("report") if isinstance(p.get("url"), dict) else None})
        n += 1
    session.flush()
    return n


METEOALARM_FEEDS = ["greece", "cyprus", "italy", "spain", "portugal", "france", "germany", "netherlands", "bulgaria", "romania"]
EMMA_CENTROIDS = Path(__file__).with_name("emma_centroids.json")


def meteoalarm(session, feeds=None, transport=None):
    cents = json.loads(EMMA_CENTROIDS.read_text()) if EMMA_CENTROIDS.exists() else {}
    n = 0
    with client(transport, timeout=60) as c:
        for feed in feeds or METEOALARM_FEEDS:
            try:
                d = get(c, f"https://feeds.meteoalarm.org/api/v1/warnings/feeds-{feed}").json()
            except Exception as e:  # noqa: BLE001
                log.info("meteoalarm %s: %s", feed, e)
                continue
            for w in d.get("warnings", []):
                a = w.get("alert", {})
                info = next((i for i in a.get("info", []) if (i.get("language") or "").startswith("en")), (a.get("info") or [{}])[0])
                for area in info.get("area", [])[:20]:
                    code = next((g["value"] for g in area.get("geocode", []) if g.get("valueName") == "EMMA_ID"), None)
                    lat, lon = (cents.get(code) or (None, None))
                    if lat is None and area.get("areaDesc"):
                        lat, lon = gr_place(f"{area['areaDesc']}, {feed.title()}")
                    upsert(session, {"source_key": f"meteoalarm:{a.get('identifier')}:{code}", "type": "weather",
                                     "subtype": info.get("event"), "severity": SEV.get((info.get("severity") or "").lower()),
                                     "title": info.get("headline") or info.get("event"), "description": (info.get("description") or "")[:2000],
                                     "lat": lat, "lon": lon, "start": _utc(info.get("onset") or info.get("effective")),
                                     "end": _utc(info.get("expires")), "country": (code or "")[:2] or None, "source": "meteoalarm",
                                     "url": info.get("web")})
                    n += 1
    session.flush()
    return n


def nws(session, transport=None):
    with client(transport, timeout=60, headers={"User-Agent": f"suite-watch ({config.DOMAIN})", "Accept": "application/geo+json"}) as c:
        d = get(c, "https://api.weather.gov/alerts/active", params={"status": "actual", "severity": "Severe,Extreme"}).json()
    n = 0
    for f in d.get("features", []):
        p = f["properties"]
        g = f.get("geometry")
        lat = lon = None
        if g and g.get("type") == "Polygon":
            ring = g["coordinates"][0]
            lon, lat = sum(x for x, _ in ring) / len(ring), sum(y for _, y in ring) / len(ring)
        upsert(session, {"source_key": f"nws:{p['id']}", "type": "weather", "subtype": p.get("event"),
                         "severity": SEV.get((p.get("severity") or "").lower()), "title": p.get("headline") or p.get("event"),
                         "description": (p.get("description") or "")[:2000], "lat": lat, "lon": lon, "geometry": g,
                         "start": _utc(p.get("onset") or p.get("effective")), "end": _utc(p.get("ends") or p.get("expires")),
                         "country": "US", "source": "nws", "url": p.get("@id")})
        n += 1
    session.flush()
    return n


def firms(session, area="world", days=1, transport=None):
    key = config.get("FIRMS_MAP_KEY")
    if not key:
        log.info("firms skipped: FIRMS_MAP_KEY not set")
        return 0
    with client(transport, timeout=120) as c:
        txt = get(c, f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/VIIRS_NOAA20_NRT/{area}/{days}").text
    n = 0
    for r in csv.DictReader(io.StringIO(txt)):
        if r.get("confidence") not in ("h", "high", "n", "nominal"):
            continue
        lat, lon = float(r["latitude"]), float(r["longitude"])
        t = datetime.strptime(f"{r['acq_date']} {r['acq_time'].zfill(4)}", "%Y-%m-%d %H%M")
        frp = float(r.get("frp") or 0)
        upsert(session, {"source_key": f"firms:{r['acq_date']}:{r['acq_time']}:{lat:.3f}:{lon:.3f}", "type": "fire", "subtype": "satellite hotspot",
                         "severity": "severe" if frp > 100 else "moderate" if frp > 20 else "minor", "title": f"Active fire hotspot (FRP {frp:.0f} MW)",
                         "lat": lat, "lon": lon, "start": t, "end": t + timedelta(hours=12), "source": "firms",
                         "url": f"https://firms.modaps.eosdis.nasa.gov/map/#d:24hrs;@{lon},{lat},11z"})
        n += 1
    session.flush()
    return n


HEDNO = "https://siteapps.deddie.gr/Outages2Public/"


def _gr_dt(s):
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4}) (\d{1,2}):(\d{2}):\d{2} (πμ|μμ)", (s or "").strip())
    if not m:
        return None
    d, mo, y, h, mi, ap = m.groups()
    h = int(h) % 12 + (12 if ap == "μμ" else 0)
    local = datetime(int(y), int(mo), int(d), h, int(mi))
    return local - timedelta(hours=2 if local.month not in range(4, 11) else 3)  # Athens -> UTC (approx. DST)


def hedno(session, transport=None, geocode=True):
    """Greek scheduled power cuts (ΔΕΔΔΗΕ), all prefectures, one request every ~2 s."""
    import time
    with client(transport, timeout=60) as c:
        page = get(c, HEDNO).text
        prefs = re.findall(r'<option value="(\d+)">([^<]+)</option>', page.split('id="PrefectureID"')[1].split("</select>")[0])
        n = 0
        for pid, pname in prefs:
            r = c.post(HEDNO + "?Length=4", data={"PrefectureID": pid, "MunicipalityID": ""}, headers={"X-Requested-With": "XMLHttpRequest"})
            if r.status_code != 200:
                continue
            for row in re.findall(r"<tr[^>]*>(.*?)</tr>", r.text, re.S)[1:]:
                cells = [re.sub(r"<[^>]+>|\s+", " ", x).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
                if len(cells) < 6:
                    continue
                start, end, muni, area, note, reason = cells[:6]
                lat, lon = gr_place(f"{muni.title()}, {pname.title()}, Greece") if geocode else (None, None)
                key = f"hedno:{pid}:{start}:{muni}:{area[:60]}"
                upsert(session, {"source_key": key[:200], "type": "power", "subtype": "scheduled outage", "severity": "minor",
                                 "title": f"Scheduled power cut: {muni.title()}", "description": f"{area} ({reason})"[:2000],
                                 "lat": lat, "lon": lon, "start": _gr_dt(start), "end": _gr_dt(end), "country": "GR", "source": "hedno",
                                 "url": HEDNO})
                n += 1
            time.sleep(2)
    session.flush()
    return n


_PLACES = None


def gr_place(q):
    """Nominatim, cached on disk (place/region-level centroids only, never street addresses of people)."""
    global _PLACES
    p = Path(config.DATA_DIR) / "gis" / "place_cache.json"
    if _PLACES is None:
        _PLACES = json.loads(p.read_text()) if p.exists() else {}
    if q in _PLACES:
        return tuple(_PLACES[q]) if _PLACES[q] else (None, None)
    from engines.rental import nominatim
    import time
    g = nominatim(q)
    time.sleep(1.1)
    _PLACES[q] = [g["lat"], g["lon"]] if g else None
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(_PLACES))
    return (g["lat"], g["lon"]) if g else (None, None)


def gtfs_rt(session, transport=None):
    """GTFS-realtime service alerts from feeds listed in GTFS_RT_FEEDS (comma-separated name=url)."""
    feeds = [x.split("=", 1) for x in (config.get("GTFS_RT_FEEDS") or "").split(",") if "=" in x]
    if not feeds:
        return 0
    try:
        from google.transit import gtfs_realtime_pb2
    except ImportError:
        log.info("gtfs-rt skipped: pip install gtfs-realtime-bindings")
        return 0
    n = 0
    with client(transport, timeout=60) as c:
        for name, url in feeds:
            fm = gtfs_realtime_pb2.FeedMessage()
            fm.ParseFromString(get(c, url).content)
            for e in fm.entity:
                if not e.HasField("alert"):
                    continue
                a = e.alert
                title = next((t.text for t in a.header_text.translation), "Service alert")
                per = a.active_period[0] if a.active_period else None
                upsert(session, {"source_key": f"gtfsrt:{name}:{e.id}", "type": "transit", "subtype": name,
                                 "severity": "moderate", "title": title[:500],
                                 "description": next((t.text for t in a.description_text.translation), "")[:2000],
                                 "start": datetime.fromtimestamp(per.start, timezone.utc).replace(tzinfo=None) if per and per.start else None,
                                 "end": datetime.fromtimestamp(per.end, timezone.utc).replace(tzinfo=None) if per and per.end else None,
                                 "source": f"gtfs-rt:{name}"})
                n += 1
    session.flush()
    return n


SOURCES = {"usgs": usgs, "gdacs": gdacs, "meteoalarm": meteoalarm, "nws": nws, "firms": firms, "hedno": hedno, "gtfs_rt": gtfs_rt}


def sync(session, only=None, transport=None):
    out = {}
    for name, fn in SOURCES.items():
        if only and name not in only:
            continue
        try:
            out[name] = fn(session, transport=transport)
            session.commit()
        except Exception as e:  # noqa: BLE001
            session.rollback()
            out[name] = f"failed: {type(e).__name__} {str(e)[:100]}"
    return out
