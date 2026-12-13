"""Cam Monitor engine: liveness checks (gentle, per source) and the snapshot proxy cache.

live  = answered with a real image (or an HLS playlist) recently, image not older than a day by its Last-Modified
stale = answers, but the picture is older than a day
dead  = 3 failed checks in a row (hidden from the map)
The proxy refreshes a picture no faster than the source's update rate (min 30 s), caps the size, and never follows a
redirect to another host. Cameras are only ever official public feeds (see ingest.cams)."""
import hashlib
import logging
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlparse

from core import config, netsafe
from core.models import Camera

log = logging.getLogger("engines.cams")
MAX_IMG = 3_000_000
IMG_MAGIC = (b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"RIFF")


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _fetch_same_host(url, transport=None, max_bytes=MAX_IMG, timeout=8):
    """netsafe fetch that refuses redirects to another host."""
    host = urlparse(url).hostname
    r = netsafe.fetch(url, max_bytes=max_bytes, timeout=timeout, max_redirects=3, transport=transport, accept="image/*,application/vnd.apple.mpegurl,*/*;q=0.5")
    if urlparse(r.url).hostname != host:
        raise netsafe.BlockedURL("redirect to another host")
    return r


def probe(cam, transport=None):
    """Returns (status, last_modified)."""
    try:
        r = _fetch_same_host(cam.url, transport, max_bytes=200_000 if cam.kind == "hls" else MAX_IMG)
    except Exception:  # noqa: BLE001
        return "fail", None
    if r.status != 200:
        return "fail", None
    if cam.kind == "hls":
        return ("live", None) if r.body[:7] == b"#EXTM3U" else ("fail", None)
    if not r.body.startswith(IMG_MAGIC):
        return "fail", None
    lm = r.headers.get("last-modified")
    try:
        lmd = parsedate_to_datetime(lm).astimezone(timezone.utc).replace(tzinfo=None) if lm else None
    except (TypeError, ValueError):
        lmd = None
    if lmd and utcnow() - lmd > timedelta(days=1):
        return "stale", lmd
    return "live", lmd


def liveness(session, limit=3000, per_source=2, workers=12, transport=None, older_than_h=6):
    """Check the cameras checked longest ago, at most `per_source` requests in flight per source."""
    cutoff = utcnow() - timedelta(hours=older_than_h)
    from sqlalchemy import func
    cams = (session.query(Camera).filter((Camera.last_check.is_(None)) | (Camera.last_check < cutoff))
            .order_by(Camera.last_check.asc().nullsfirst(), func.random()).limit(limit).all())
    # interleave sources so every source's few slots stay busy
    by = defaultdict(list)
    for c in cams:
        by[c.source].append(c)
    cams = [c for grp in zip_longest(*by.values()) for c in grp if c is not None]
    sems = defaultdict(lambda: threading.Semaphore(per_source))

    def run(c):
        with sems[c.source]:
            res = probe(c, transport)
            time.sleep(0.2)
            return c.id, res
    out = defaultdict(int)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for cid, (st, lm) in ex.map(run, cams):
            c = session.get(Camera, cid)
            c.last_check = utcnow()
            if st == "fail":
                c.fails = (c.fails or 0) + 1
                c.status = "dead" if c.fails >= 3 else (c.status if c.status in ("live", "stale") else "unknown")
            else:
                c.fails, c.status, c.last_ok = 0, st, utcnow()
            out[c.status] += 1
    session.flush()
    return dict(out)


def cache_dir():
    d = Path(config.DATA_DIR) / "camcache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def snapshot(cam, transport=None):
    """(bytes, content_type, age_s). Served from cache when younger than the source's update rate (min 30 s)."""
    if cam.kind != "image":
        raise ValueError("not an image camera")
    p = cache_dir() / f"{cam.id}.img"
    ttl = max(30, cam.update_rate_s or 60)
    if p.exists() and time.time() - p.stat().st_mtime < ttl:
        return p.read_bytes(), _ctype(p.read_bytes()[:4]), int(time.time() - p.stat().st_mtime)
    r = _fetch_same_host(cam.url, transport)
    if r.status != 200 or not r.body.startswith(IMG_MAGIC) or r.truncated:
        if p.exists():  # serve the last good picture rather than nothing
            return p.read_bytes(), _ctype(p.read_bytes()[:4]), int(time.time() - p.stat().st_mtime)
        raise IOError(f"camera answered {r.status}")
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(r.body)
    tmp.replace(p)
    return r.body, _ctype(r.body[:4]), 0


def _ctype(head):
    return "image/png" if head.startswith(b"\x89PNG") else "image/gif" if head.startswith(b"GIF8") else \
        "image/webp" if head.startswith(b"RIFF") else "image/jpeg"


def clusters(session, bbox, zoom, kinds=None, sources=None, countries=None, max_points=400):
    """GeoJSON for the visible area: single cameras when few, grid clusters when many."""
    s, w, n, e = bbox
    q = session.query(Camera.id, Camera.lat, Camera.lon, Camera.status, Camera.kind, Camera.name, Camera.source) \
        .filter(Camera.status.in_(("live", "stale")), Camera.lat.between(s, n), Camera.lon.between(w, e))
    if kinds:
        q = q.filter(Camera.kind.in_(kinds))
    if sources:
        q = q.filter(Camera.source.in_(sources))
    if countries:
        q = q.filter(Camera.country.in_(countries))
    rows = q.all()
    if len(rows) <= max_points or zoom >= 13:
        return {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [r.lon, r.lat]},
             "properties": {"id": r.id, "status": r.status, "kind": r.kind, "name": r.name, "source": r.source}} for r in rows]}
    cell = 360 / (2 ** (zoom + 2))
    grid = defaultdict(lambda: [0, 0.0, 0.0, 0])
    for r in rows:
        g = grid[(int(r.lat // cell), int(r.lon // cell))]
        g[0] += 1
        g[1] += r.lat
        g[2] += r.lon
        g[3] += r.status == "live"
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [v[2] / v[0], v[1] / v[0]]},
         "properties": {"cluster": True, "count": v[0], "live": v[3]}} for v in grid.values()]}


def cam_key(url):
    return hashlib.sha1(url.encode()).hexdigest()[:12]
