"""Phase 6 (Watch): Cam Monitor sources/liveness/proxy, Disruptions normalisation, E5 events-only logic, Geo-Truth,
satellite passes, Asset Tracker maths, Narrative spikes, API. Offline."""
import io
import json
from datetime import date, datetime, timedelta

import httpx
import numpy as np
import pytest

from core.models import Camera, CamStat, DisruptionEvent


def _jpeg(color=(90, 140, 220), size=(64, 48)):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG")
    return b.getvalue()


def test_cam_validation_and_dedupe(session):
    from ingest import cams
    assert cams._host_ok("https://cwwp2.dot.ca.gov/x.jpg", ("dot.ca.gov",))
    assert not cams._host_ok("http://cwwp2.dot.ca.gov/x.jpg", ("dot.ca.gov",))
    assert not cams._host_ok("https://evil-dot.ca.gov.example.com/x.jpg", ("dot.ca.gov",))
    base = {"source": "t", "country": "US", "kind": "image", "url": "https://a.dot.ca.gov/1.jpg", "update_rate_s": 60}
    n = cams.upsert(session, [{**base, "source_id": "1", "lat": 37.0, "lon": -122.0},
                              {**base, "source_id": "2", "lat": 37.00005, "lon": -122.00005},   # 7 m away: duplicate
                              {**base, "source_id": "3", "lat": 0.0, "lon": 0.0},              # null island
                              {**base, "source_id": "4", "lat": 51.5, "lon": -0.1}])            # outside the US box
    assert n == 1 and session.query(Camera).count() == 1


def test_clusters(session):
    for i in range(500):
        session.add(Camera(source="t", source_id=str(i), lat=40 + (i % 20) * 0.01, lon=-74 + (i // 20) * 0.01, kind="image",
                           url="https://x.gov/a.jpg", status="live"))
    session.flush()
    from engines.cams import clusters
    g = clusters(session, (39, -75, 41, -73), zoom=5)
    assert g["features"] and all(f["properties"].get("cluster") for f in g["features"])
    assert sum(f["properties"]["count"] for f in g["features"]) == 500
    assert len(clusters(session, (40.0, -74.0, 40.03, -73.97), zoom=15)["features"]) < 500


def test_probe_and_snapshot_cache(session, monkeypatch, tmp_path):
    from engines import cams as ec
    hits = {"n": 0}

    def h(req):
        hits["n"] += 1
        if req.url.host == "cams.dot.example.gov":
            if req.url.path == "/moved.jpg":
                return httpx.Response(302, headers={"location": "https://elsewhere.example.com/x.jpg"})
            return httpx.Response(200, content=_jpeg(), headers={"content-type": "image/jpeg", "last-modified": "Sat, 12 Dec 2026 10:00:00 GMT"})
        return httpx.Response(404)
    t = httpx.MockTransport(h)
    monkeypatch.setattr("core.netsafe._soft_resolve", lambda host, port: ["93.184.216.34"], raising=False)
    c = Camera(source="t", source_id="1", lat=1, lon=1, kind="image", url="https://cams.dot.example.gov/1.jpg", update_rate_s=60)
    session.add(c)
    session.flush()
    st, _ = ec.probe(c, t)
    assert st in ("live", "stale")
    body, ctype, age = ec.snapshot(c, t)
    n = hits["n"]
    body2, _, age2 = ec.snapshot(c, t)
    assert body2 == body and hits["n"] == n and ctype == "image/jpeg"  # served from cache within the update rate
    c2 = Camera(source="t", source_id="2", lat=1, lon=1, kind="image", url="https://cams.dot.example.gov/moved.jpg")
    assert ec.probe(c2, t)[0] == "fail"  # redirect to another host refused


def test_disruption_normalisation(session, monkeypatch):
    from ingest import disruptions as d
    usgs = {"features": [{"id": "us7000", "geometry": {"type": "Point", "coordinates": [23.5, 38.1, 10]},
                          "properties": {"mag": 6.2, "place": "10 km N of Somewhere", "time": 1765500000000, "type": "earthquake", "url": "https://usgs"}}]}
    t = httpx.MockTransport(lambda r: httpx.Response(200, json=usgs))
    assert d.usgs(session, transport=t) == 1
    e = session.query(DisruptionEvent).one()
    assert e.type == "earthquake" and e.severity == "severe" and e.lat == 38.1
    assert d._gr_dt("12/12/2026 8:30:00 πμ") == datetime(2026, 12, 12, 6, 30)
    assert d._gr_dt("12/12/2026 3:00:00 μμ") == datetime(2026, 12, 12, 13, 0)


def test_hedno_parse(session, monkeypatch):
    from ingest import disruptions as d
    page = '<select id="PrefectureID"><option value="">x</option><option value="40">ΜΕΣΣΗΝΙΑΣ</option></select>'
    table = ("<table><tr><th>Από</th></tr><tr><td>12/12/2026 8:30:00 πμ</td><td>12/12/2026 10:30:00 πμ</td><td>ΚΑΛΑΜΑΤΑΣ</td>"
             "<td>Οδός Κρήτης</td><td></td><td>Κατασκευές</td></tr></table>")
    t = httpx.MockTransport(lambda r: httpx.Response(200, text=page if r.method == "GET" else table))
    monkeypatch.setattr(d, "gr_place", lambda q: (37.04, 22.11))
    monkeypatch.setattr("time.sleep", lambda s: None)
    assert d.hedno(session, transport=t) == 1
    e = session.query(DisruptionEvent).one()
    assert e.type == "power" and e.country == "GR" and "Καλαματας" in e.title.replace("ά", "α").title().replace("Καλαματας", "Καλαματας")


def test_vision_events_only():
    from engines.vision import events_for
    t0 = datetime(2026, 12, 12, 10, 0)
    occ_empty = np.zeros((8, 8), int).tolist()
    stuck = np.zeros((8, 8), int)
    stuck[5, 2:6] = 1
    hist = [CamStat(camera_id=1, at=t0 - timedelta(hours=10 - i), persons=2, vehicles=3, occupancy=occ_empty, fire_px=0) for i in range(8)]
    recent = [CamStat(camera_id=1, at=t0 + timedelta(minutes=4 * i), persons=40 if i == 4 else 2, vehicles=6, occupancy=stuck.tolist(),
                      fire_px=0.02 if i >= 3 else 0) for i in range(5)]
    ev = {e[0] for e in events_for(hist + recent, None)}
    assert ev == {"crowding", "traffic stopped", "possible fire"}
    assert not hasattr(CamStat, "plate") and not hasattr(CamStat, "face")  # schema stores counts only


def test_vision_detector_runs_if_model_present():
    from core import config
    if not (config.DATA_DIR / "models" / "yolox_nano.onnx").exists():
        pytest.skip("model not downloaded")
    from engines.vision import analyse
    a = analyse(_jpeg(size=(320, 240)))
    assert set(a) == {"persons", "vehicles", "occupancy", "fire_px", "img_hash"} and a["persons"] == 0


def test_sun_position_known_values():
    from engines.geotruth.sun import sun_position
    noon = sun_position(37.97, 23.72, datetime(2024, 6, 21, 10, 26))   # solar noon in Athens on the solstice (UTC)
    assert noon["elevation"] == pytest.approx(75.5, abs=0.5) and 170 < noon["azimuth"] < 190
    night = sun_position(37.97, 23.72, datetime(2024, 12, 21, 22, 0))
    assert night["elevation"] < -40


def test_geotruth_contradictions(monkeypatch):
    from engines.geotruth import report
    monkeypatch.setattr(report, "weather", lambda *a, **k: {"cloud_cover": 100, "precipitation": 2.0, "snowfall": 0, "weather_code": 63, "is_day": 1})
    blue = _jpeg((80, 140, 230), (120, 90))
    r = report.check(blue, 37.97, 23.72, datetime.fromisoformat("2024-12-21T23:30+02:00"), use_satellite=False)
    assert r["verdict"] == "contradicted" and any(c["check"] == "daylight" for c in r["checks"])
    r = report.check(blue, 37.97, 23.72, datetime.fromisoformat("2024-06-21T13:00+03:00"), use_satellite=False)
    assert r["verdict"] == "contradicted" and any(c["check"] == "weather" and c["verdict"] == "contradicts" for c in r["checks"])
    r = report.check(blue, 37.97, 23.72, datetime.fromisoformat("2024-06-21T13:00+03:00"), shadow_az=(r["sun"]["azimuth"] + 180) % 360, use_satellite=False)
    assert any(c["check"] == "shadow" and c["verdict"] == "supports" for c in r["checks"])


def test_skyline_compare():
    from engines.geotruth.dem import compare
    az = list(range(360))
    el = [5 * np.sin(np.radians(a * 3)) + (10 if 80 < a < 100 else 0) for a in az]
    prof = {"azimuth": az, "elevation": el}
    xs = np.linspace(0, 1, 30)
    trace = [(x, -np.interp((90 - 30 + x * 60) % 360, az, el) / 50 + 0.5) for x in xs]
    r = compare(prof, trace, heading=95, hfov=60)
    assert r["match"] and abs(r["best_heading"] - 90) <= 2


def test_space_subpoint():
    from sgp4.api import Satrec
    from engines import space
    l1 = "1 40697U 15028A   26345.48724876  .00000014  00000+0  21881-4 0  9996"
    l2 = "2 40697  98.5652  58.6060 0001163  97.2016 262.9301 14.30823617800713"
    s = Satrec.twoline2rv(l1, l2)
    sp = space.subpoint(s, datetime(2026, 12, 12, 12, 0))
    assert sp and -90 <= sp[0] <= 90 and -180 <= sp[1] <= 180


def test_ais_gaps_and_sts():
    from engines.assets import ais_gaps, sts_candidates
    t0 = datetime(2026, 1, 1)
    tr = [(t0, 35.0, 24.0, 10), (t0 + timedelta(hours=1), 35.1, 24.1, 10), (t0 + timedelta(hours=12), 35.9, 25.0, 10)]
    g = ais_gaps(tr)
    assert len(g) == 1 and g[0]["hours"] == 11.0
    a = [(t0 + timedelta(minutes=30 * i), 35.5, 22.5, 0.3) for i in range(6)]
    b = [(t0 + timedelta(minutes=30 * i), 35.5015, 22.5, 0.2) for i in range(6)]
    c = [(t0 + timedelta(minutes=30 * i), 36.5, 22.5, 12) for i in range(6)]
    s = sts_candidates({"111": a, "222": b, "333": c})
    assert [(x["a"], x["b"]) for x in s] == [("111", "222")] and s[0]["hours"] == 2.5


def test_narrative_spikes():
    from engines.narrative import spikes
    series = [(date(2026, 1, 1) + timedelta(days=i), 1.0 + (i % 3) * 0.1) for i in range(40)]
    series[35] = (series[35][0], 9.0)
    sp = spikes(series)
    assert [s["day"] for s in sp] == [str(series[35][0])]


def test_watch_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from core import db
    url = f"sqlite:///{tmp_path / 'w.db'}"
    db.init_db(url)
    s = db.make_session(url)
    s.add(Camera(source="nyc", source_id="1", lat=40.7, lon=-74.0, kind="image", url="https://webcams.nyctmc.org/1", status="live", attribution="NYC DOT"))
    s.add(DisruptionEvent(source_key="usgs:x", type="earthquake", severity="severe", title="M6", lat=38, lon=23, start=datetime.utcnow(), source="usgs"))
    s.commit()
    from web import app as appmod
    from web.deps import get_session

    def _s():
        x = db.make_session(url)
        try:
            yield x
        finally:
            x.close()
    appmod.app.dependency_overrides[get_session] = _s
    c = TestClient(appmod.app)
    try:
        assert c.get("/api/cams", params={"bbox": "40,-75,41,-73", "zoom": 14}).json()["features"][0]["properties"]["id"] == 1
        st = c.get("/api/cams/stats").json()
        assert st["live"] == 1 and st["sources"][0]["attribution"] == "NYC DOT"
        assert c.get("/api/disruptions").json()["features"][0]["properties"]["type"] == "earthquake"
        r = c.get("/tools/cams")
        assert r.status_code == 200 and "media-src" in r.headers["content-security-policy"]
        for p in ("/tools/watch", "/tools/geo-truth"):
            assert c.get(p).status_code == 200
        from engines.geotruth import report
        monkeypatch.setattr(report, "weather", lambda *a, **k: None)
        r = c.post("/api/geotruth", files={"file": ("a.jpg", _jpeg(), "image/jpeg")},
                   data={"lat": "37.97", "lon": "23.72", "when": "2024-06-21T13:00+03:00"})
        assert r.status_code == 200 and r.json()["verdict"] in ("consistent", "unclear", "contradicted")
        assert c.post("/api/geotruth", files={"file": ("a.jpg", _jpeg(), "image/jpeg")}, data={"lat": "1", "lon": "1", "when": "nope"}).status_code == 400
    finally:
        appmod.app.dependency_overrides.clear()
    assert json is not None
