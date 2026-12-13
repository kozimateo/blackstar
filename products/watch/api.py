"""Watch: Cam Monitor, Disruptions layer, satellite passes, Geo-Truth, Asset Tracker and Narrative Radar."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func

from core.models import AssetSighting, Camera, DisruptionEvent
from products.shield.common import RateLimit, page
from web.deps import get_session

router = APIRouter()
rl_api = RateLimit(per_minute=120)
rl_snap = RateLimit(per_minute=90)
rl_gt = RateLimit(per_minute=4)
HLS_HOSTS = "https://*.dot.ca.gov https://*.deldot.gov https://*.wowza.com https://*.skyvdn.com https://*.goakamai.org"
CAM_CSP = ("default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
           f"connect-src 'self' {HLS_HOSTS}; media-src 'self' blob: {HLS_HOSTS}; worker-src 'self' blob:; frame-ancestors 'none'; "
           "base-uri 'none'; form-action 'self'")


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _bbox(b):
    try:
        s, w, n, e = (float(x) for x in b.split(","))
    except ValueError as err:
        raise HTTPException(400, "bbox = south,west,north,east") from err
    return s, w, n, e


@router.get("/tools/cams")
def cams_page():
    r = page("cams.html")
    r.headers["Content-Security-Policy"] = CAM_CSP
    return r


@router.get("/api/cams")
def api_cams(bbox: str, zoom: int = Query(3, ge=0, le=20), kind: str | None = None, source: str | None = None,
             country: str | None = None, s=Depends(get_session), _=Depends(rl_api)):
    from engines.cams import clusters
    return clusters(s, _bbox(bbox), zoom, kinds=[kind] if kind else None, sources=[source] if source else None,
                    countries=[country] if country else None)


@router.get("/api/cams/stats")
def api_cam_stats(s=Depends(get_session), _=Depends(rl_api)):
    rows = s.query(Camera.source, Camera.status, func.count()).group_by(Camera.source, Camera.status).all()
    by = {}
    for src, st, n in rows:
        by.setdefault(src, {"live": 0, "stale": 0, "dead": 0, "unknown": 0})[st] = n
    attrib = {src: a for src, a in s.query(Camera.source, Camera.attribution).distinct()}
    return {"live": sum(v["live"] for v in by.values()), "stale": sum(v["stale"] for v in by.values()),
            "sources": [{"source": k, **v, "attribution": attrib.get(k)} for k, v in sorted(by.items())]}


@router.get("/api/cam/{cid}")
def api_cam(cid: int, s=Depends(get_session), _=Depends(rl_api)):
    c = s.get(Camera, cid)
    if not c or c.status == "dead":
        raise HTTPException(404, "camera not found")
    return {"id": c.id, "name": c.name, "lat": c.lat, "lon": c.lon, "direction": c.direction, "kind": c.kind, "source": c.source,
            "region": c.region, "country": c.country, "status": c.status, "attribution": c.attribution, "licence": c.licence,
            "stream": c.url if c.kind == "hls" else None, "update_rate_s": c.update_rate_s,
            "last_ok": c.last_ok.isoformat() + "Z" if c.last_ok else None}


@router.get("/snap/{cid}")
async def snap(cid: int, s=Depends(get_session), _=Depends(rl_snap)):
    from engines.cams import snapshot
    c = s.get(Camera, cid)
    if not c or c.kind != "image" or c.status == "dead":
        raise HTTPException(404, "no snapshot")
    try:
        body, ctype, age = await run_in_threadpool(snapshot, c)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, "camera not answering") from e
    return Response(body, media_type=ctype, headers={"Cache-Control": f"public, max-age={max(30, c.update_rate_s or 60)}",
                                                     "X-Age": str(age), "Content-Security-Policy": "default-src 'none'"})


@router.get("/api/geocode")
async def api_geocode(q: str = Query(min_length=2, max_length=120), _=Depends(rl_api)):
    """Place-name search for the map (server-side, so visitors' IPs never go to a third party)."""
    from ingest.disruptions import gr_place
    lat, lon = await run_in_threadpool(gr_place, q)
    return {"lat": lat, "lon": lon}


@router.get("/api/disruptions")
def api_disruptions(bbox: str | None = None, types: str | None = None, hours: int = Query(48, ge=1, le=720),
                    s=Depends(get_session), _=Depends(rl_api)):
    now = utcnow()
    q = s.query(DisruptionEvent).filter(DisruptionEvent.lat.isnot(None),
                                        (DisruptionEvent.end.is_(None)) | (DisruptionEvent.end >= now - timedelta(hours=6)),
                                        (DisruptionEvent.start.is_(None)) | (DisruptionEvent.start >= now - timedelta(hours=hours)) |
                                        (DisruptionEvent.end >= now))
    if bbox:
        so, w, n, e = _bbox(bbox)
        q = q.filter(DisruptionEvent.lat.between(so, n), DisruptionEvent.lon.between(w, e))
    if types:
        q = q.filter(DisruptionEvent.type.in_(types.split(",")))
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [d.lon, d.lat]},
              "properties": {"id": d.id, "type": d.type, "subtype": d.subtype, "severity": d.severity, "title": d.title,
                             "description": (d.description or "")[:500], "start": d.start.isoformat() + "Z" if d.start else None,
                             "end": d.end.isoformat() + "Z" if d.end else None, "source": d.source, "url": d.url}}
             for d in q.order_by(DisruptionEvent.start.desc().nullslast()).limit(3000)]
    return {"type": "FeatureCollection", "features": feats}


@router.get("/api/passes")
async def api_passes(lat: float = Query(ge=-85, le=85), lon: float = Query(ge=-180, le=180), hours: int = Query(96, ge=6, le=240),
                     _=Depends(rl_api)):
    from engines import space
    return await run_in_threadpool(space.next_passes, lat, lon, hours)


@router.get("/tools/watch")
def watch_page():
    return page("watch.html")


@router.get("/tools/geo-truth")
def geotruth_page():
    return page("geotruth.html")


@router.post("/api/geotruth")
async def api_geotruth(file: UploadFile = File(...), lat: float = Form(...), lon: float = Form(...), when: str = Form(...),
                       event: str | None = Form(None), shadow_az: float | None = Form(None), shadow_ratio: float | None = Form(None),
                       heading: float | None = Form(None), hfov: float = Form(60.0), skyline: str | None = Form(None),
                       _=Depends(rl_gt)):
    import json
    from engines.geotruth.report import MAX_BYTES, check
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "file too large (max 40 MB)")
    try:
        t = datetime.fromisoformat(when.replace("Z", "+00:00"))
    except ValueError as e:
        raise HTTPException(400, "time must be ISO, e.g. 2024-08-11T15:30+03:00") from e
    kind = "video" if (file.content_type or "").startswith("video/") else "image"
    trace = json.loads(skyline) if skyline else None
    try:
        return await run_in_threadpool(check, data, lat, lon, t, kind=kind, event=event or None, shadow_az=shadow_az,
                                       shadow_ratio=shadow_ratio, heading=heading, hfov=hfov, skyline_trace=trace)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    finally:
        del data


@router.get("/api/assets")
def api_assets(kind: str = "aircraft", hours: int = Query(2, ge=1, le=72), s=Depends(get_session), _=Depends(rl_api)):
    since = utcnow() - timedelta(hours=hours)
    sub = s.query(AssetSighting.ident, func.max(AssetSighting.at).label("at")).filter(AssetSighting.kind == kind, AssetSighting.at >= since) \
        .group_by(AssetSighting.ident).subquery()
    rows = s.query(AssetSighting).join(sub, (AssetSighting.ident == sub.c.ident) & (AssetSighting.at == sub.c.at)).all()
    return {"type": "FeatureCollection", "attribution": "ADS-B: adsb.lol (ODbL); labels: plane-alert-db (ODbL)",
            "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r.lon, r.lat]},
                          "properties": {"ident": r.ident, "name": r.name, "operator": r.operator, "category": r.category,
                                         "speed": r.speed, "heading": r.heading, "at": r.at.isoformat() + "Z"}} for r in rows]}


@router.get("/api/narrative")
def api_narrative(topic: str | None = None, s=Depends(get_session), _=Depends(rl_api)):
    from engines import narrative
    if not topic:
        return {"topics": narrative.topics()}
    return narrative.radar(s, topic)
