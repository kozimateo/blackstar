"""Phase 5: satellite engine maths, Plot Watch persistence, Ghost/Subsidy/Permit/Burn/Ground detectors, Rental Check,
COG range reads. All offline (synthetic rasters and pages)."""
import io
import json
from datetime import date

import httpx
import numpy as np
import pytest

from core.models import BurnArea, Flag, Footprint, GroundPoint, Parcel, Permit, PlotAlert, ProjectSite, SubsidyClaim
from core.resolve import upsert_entity
from detectors.base import run_detectors
from engines import sat


def ix(ndvi, ndbi, nbr, bright, shape=(10, 10)):
    return {k: np.full(shape, v, "float32") for k, v in (("ndvi", ndvi), ("ndbi", ndbi), ("nbr", nbr), ("bright", bright))}


def test_change_kinds():
    forest = ix(0.7, -0.3, 0.6, 0.05)
    burnt = ix(0.15, 0.1, -0.2, 0.04)
    built = ix(0.1, 0.05, 0.0, 0.15)
    c = sat.change(forest, burnt)
    assert c["burn"]["pixels"] == 100 and c["built_up"]["pixels"] == 0
    c = sat.change(forest, built)
    assert c["built_up"]["pixels"] == 100 and c["burn"]["pixels"] == 0 and c["built_up"]["area_m2"] == 40_000
    assert sat.change(forest, forest)["vegetation_loss"]["pixels"] == 0


def test_composite_median_ignores_clouds():
    a, b, c = ix(0.7, 0, 0, 0), ix(np.nan, 0, 0, 0), ix(0.5, 0, 0, 0)
    assert float(sat.composite([a, b, c])["ndvi"][0, 0]) == pytest.approx(0.6)


def test_plotwatch_needs_two_passes(session, monkeypatch):
    from engines.sat import plotwatch
    poly = {"type": "Polygon", "coordinates": [[[23.9, 38.2], [23.905, 38.2], [23.905, 38.205], [23.9, 38.205], [23.9, 38.2]]]}
    p = plotwatch.make(session, "alice", "test plot", poly)
    p.last_scene_date = date(2024, 8, 1)
    scenes = [{"id": f"s{i}", "date": date(2024, 8, d), "assets": {}} for i, d in enumerate((5, 10, 15))]
    monkeypatch.setattr(sat, "scenes", lambda *a, **k: scenes)
    forest = ix(0.7, -0.3, 0.6, 0.05)
    burnt = ix(0.15, 0.1, -0.2, 0.04)
    seq = {"s0": forest, "s1": burnt, "s2": burnt}

    def fake_read(sc, **k):
        v = seq[sc["id"]]
        return {"_clear": np.ones((10, 10), bool), "_inside": np.ones((10, 10), bool), "red": np.full((10, 10), .05),
                "green": np.full((10, 10), .05), "blue": np.full((10, 10), .05), "_ix": v}
    monkeypatch.setattr(sat, "read_scene", fake_read)
    monkeypatch.setattr(sat, "indices", lambda b: b["_ix"])
    monkeypatch.setattr(plotwatch, "_baseline", lambda g, d, cache: (forest, fake_read(scenes[0])))
    alerts = plotwatch.check(session, p, until=date(2024, 8, 20), alert=False)
    assert len(alerts) == 1 and alerts[0].kind == "burn" and alerts[0].first_seen == date(2024, 8, 10)
    assert alerts[0].confirmed == date(2024, 8, 15) and session.query(PlotAlert).count() == 1


def test_plotwatch_rejects_bad_polygons(session):
    from engines.sat import plotwatch
    with pytest.raises(ValueError):
        plotwatch.make(session, "a", "x", {"type": "Point", "coordinates": [0, 0]})
    with pytest.raises(ValueError):
        plotwatch.make(session, "a", "x", {"type": "Polygon", "coordinates": [[[20, 38], [21, 38], [21, 39], [20, 39], [20, 38]]]})


def _run(session, ids):
    from core.pipeline import load_detectors
    from core.resolve import resolve
    resolve(session)
    load_detectors()
    run_detectors(session, ids=ids, ctx={})
    return {d: session.query(Flag).filter_by(detector_id=d).all() for d in ids}


def test_ghost_detectors(session, tmp_path, monkeypatch):
    nochange = {"built_up": {"pixels": 0}, "vegetation_loss": {"pixels": 0}, "burn": {"pixels": 0}, "_delta": {"ndbi": 0.005, "bright": 0.002}}
    change = {"built_up": {"pixels": 40}, "vegetation_loss": {"pixels": 50}, "burn": {"pixels": 0}, "_delta": {"ndbi": 0.2, "bright": 0.05}}
    ben = upsert_entity(session, "public_body", "Dimos Test", "GR", ids={"registry": "GRPB-T"})
    session.add_all([
        ProjectSite(source_key="g1", name="Κατασκευή οδού Α", lat=38.0, lon=23.0, funded_amount=6e6, beneficiary_id=ben.id, shared_point=1,
                    end_date=date(2022, 1, 1), nuts2="EL30", sat={"now": nochange}),
        ProjectSite(source_key="g2", name="Κατασκευή οδού Β", lat=38.1, lon=23.1, funded_amount=2e6, shared_point=1, end_date=date(2022, 1, 1),
                    sat={"now": change, "at_end": nochange}),
        ProjectSite(source_key="g3a", name="Ανάπλαση πλατείας Αγίου Νικολάου", programme="P1", fund="ERDF", lat=37.5, lon=22.5, shared_point=2, funded_amount=1e6),
        ProjectSite(source_key="g3b", name="Ανάπλαση πλατείας Αγίου Νικολάου", programme="P2", fund="CF", lat=37.5001, lon=22.5001, shared_point=2, funded_amount=9e5),
        ProjectSite(source_key="g4", name="Harbour", lat=36.0, lon=24.0, funded_amount=1e6, nuts2="EL30", shared_point=1)])
    session.flush()
    # tiny NUTS file: EL30 = a box around Athens; the harbour point lies in the sea far away
    from core import config
    gis = config.DATA_DIR / "gis"
    gis.mkdir(parents=True, exist_ok=True)
    (gis / "nuts2_2021_01m.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"NUTS_ID": "EL30"}, "geometry": {"type": "Polygon", "coordinates": [[[22.8, 37.6], [24.2, 37.6], [24.2, 38.4], [22.8, 38.4], [22.8, 37.6]]]}}]}))
    from engines.sat import regions
    regions._load.cache_clear()
    by = _run(session, ["G01", "G02", "G03", "G04"])
    assert [f.refs["project"] for f in by["G01"]] == [session.query(ProjectSite).filter_by(source_key="g1").one().id]
    assert by["G01"][0].strength == 0.9
    assert len(by["G02"]) == 1 and len(by["G03"]) == 1
    assert len(by["G04"]) == 1 and "at sea" in by["G04"][0].summary


def test_subsidy_detectors(session):
    from shapely.geometry import box
    session.add(Parcel(source_key="p1", geom_wkt=box(5, 52, 5.001, 52.001).wkt, lat=52.0005, lon=5.0005, area_ha=0.7, country="NL",
                       year=2025, claimed_use="Grasland, blijvend", use_class="permanent_grassland",
                       sat={"year": 2025, "ndvi_by_season": [0.12, 0.15, 0.11, None], "worldcover": 50}))
    session.add(Parcel(source_key="p2", geom_wkt=box(5.01, 52, 5.011, 52.001).wkt, lat=52.0, lon=5.01, area_ha=1, country="NL",
                       year=2025, claimed_use="Grasland, blijvend", use_class="permanent_grassland",
                       sat={"year": 2025, "ndvi_by_season": [0.6, 0.8, 0.7, 0.5]}))
    a = upsert_entity(session, "company", "Farm A BV", "NL", ids={"vat": "NL001"})
    b = upsert_entity(session, "company", "Farm B BV", "NL", ids={"vat": "NL002"})
    session.flush()
    p3 = Parcel(source_key="p3", geom_wkt=box(6, 52, 6.002, 52.002).wkt, lat=52.001, lon=6.001, area_ha=2)
    p4 = Parcel(source_key="p4", geom_wkt=box(6.001, 52, 6.003, 52.002).wkt, lat=52.001, lon=6.002, area_ha=2)
    session.add_all([p3, p4])
    session.flush()
    session.add_all([SubsidyClaim(beneficiary_id=a.id, year=2024, amount=5000, parcel_ids=[p3.id], animals=60, region="R1", country="NL"),
                     SubsidyClaim(beneficiary_id=b.id, year=2024, amount=5000, parcel_ids=[p4.id], region="R1", country="NL"),
                     SubsidyClaim(beneficiary_id=b.id, year=2023, amount=150_000, region="R2", country="NL"),
                     SubsidyClaim(beneficiary_id=b.id, year=2024, amount=300_000, region="R2", country="NL")])
    session.flush()
    by = _run(session, ["S01", "S02", "S04", "S06"])
    assert len(by["S01"]) == 1 and by["S01"][0].strength == 0.9 and "built-up" in by["S01"][0].summary
    assert len(by["S02"]) == 1 and by["S02"][0].metrics["overlap"] == pytest.approx(0.5, abs=0.05)
    assert len(by["S04"]) == 1 and by["S04"][0].metrics["region"] == "R2"
    assert len(by["S06"]) == 1


def test_permit_gap(session):
    session.add_all([Permit(source_key="pm1", city="nyc", kind="new_building", issued=date(2021, 5, 1), lat=40.7, lon=-74.0, url="bin:1"),
                     Footprint(source_key="f1", city="nyc", source="nyc bin:1", first_seen=date(2023, 1, 1), lat=40.75, lon=-73.9, area_m2=300),
                     Footprint(source_key="f2", city="nyc", source="nyc bin:2", first_seen=date(2023, 1, 1), lat=40.7002, lon=-74.0002, area_m2=300),
                     Footprint(source_key="f3", city="nyc", source="nyc bin:3", first_seen=date(2023, 1, 1), lat=40.8, lon=-73.8, area_m2=200)])
    session.flush()
    fl = _run(session, ["PG01"])["PG01"]
    keys = {session.get(Footprint, f.refs["footprint"]).source_key for f in fl}
    assert keys == {"f3"}  # f1 has a permit on its building id, f2 has one within 50 m


def test_burn_detectors(session):
    from shapely.geometry import box
    session.add_all([BurnArea(source_key="b1", fire_date=date(2018, 7, 23), area_ha=1200, geom_wkt=box(23.9, 38.0, 24.0, 38.1).wkt,
                              place="Μάτι, Ανατολική Αττική", sat={"forest_share_pct": 70, "w3": {"built_ha": 3.2, "valid_ha": 400}}),
                     BurnArea(source_key="b2", fire_date=date(2024, 8, 11), area_ha=900, geom_wkt=box(23.92, 38.02, 24.02, 38.12).wkt, place="x")])
    session.flush()
    by = _run(session, ["BB02", "BB04"])
    assert len(by["BB02"]) == 1 and by["BB02"][0].strength == 0.8 and "arson" not in by["BB02"][0].summary.lower()
    assert len(by["BB04"]) == 1


def test_ground_watch(session, monkeypatch):
    from datetime import timedelta
    from ingest import egms
    d0 = date(2019, 1, 1)
    def ts(v1, v2):
        return [(d0 + timedelta(days=12 * i), (v1 if i < 50 else v2) * 12 * i / 365.25) for i in range(100)]
    pts = []
    for i in range(8):  # on the bridge: sinking -12 mm/yr, faster later; two ends moving differently
        pts.append({"lon": 23.7 + i * 0.0002, "lat": 38.0, "v": -14 if i < 4 else -4, "ts": ts(-6, -14)})
    for i in range(12):  # surroundings: stable
        pts.append({"lon": 23.7 + i * 0.0006, "lat": 38.004, "v": -1, "ts": ts(-1, -1)})
    bridge = {"key": "osm:way/1", "name": "Test bridge", "kind": "bridge", "geom": [(23.6995, 38.0), (23.7016, 38.0)]}
    assert egms.aggregate(session, pts, [bridge]) == 1
    by = _run(session, ["GW01", "GW02", "GW03"])
    assert len(by["GW01"]) == 1 and "needs engineering inspection" in by["GW01"][0].summary
    assert len(by["GW02"]) == 1 and len(by["GW03"]) == 1
    assert session.query(GroundPoint).one().n_points == 8


LISTING = b"""<html><head><title>Sea view flat</title>
<meta property="og:title" content="Sea view flat in Plaka">
<meta property="og:image" content="https://img.example-rentals.test/a.jpg">
<script type="application/ld+json">{"@type":"Apartment","address":{"streetAddress":"Adrianou 1","addressLocality":"Athens","addressCountry":"GR"},
"offers":{"price":"35","priceCurrency":"EUR"}}</script></head>
<body>Lovely flat. To book, pay by bank transfer and contact me on WhatsApp. <a href="https://secure-pay-booking.test/checkout">Pay</a></body></html>"""
REAL = b"""<html><head><meta property="og:title" content="Quiet studio"><meta property="og:image" content="https://img.example-rentals.test/b.jpg"></head>
<body>Book through the platform.<script>{"htmlText":"1234567","readMoreButton":null},"title":"Registration Details"</script></body></html>"""


def _png(seed):
    from PIL import Image
    rnd = np.random.default_rng(seed)
    im = Image.fromarray((rnd.random((64, 64, 3)) * 255).astype("uint8"))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_rental_check(session, monkeypatch):
    from engines import rental
    imgs = {"a.jpg": _png(1), "b.jpg": _png(2)}

    def h(req):
        if req.url.host == "img.example-rentals.test":
            return httpx.Response(200, content=imgs[req.url.path.strip("/")], headers={"content-type": "image/png"})
        if "scam" in req.url.path:
            return httpx.Response(200, content=LISTING, headers={"content-type": "text/html"})
        return httpx.Response(200, content=REAL, headers={"content-type": "text/html"})
    t = httpx.MockTransport(h)
    monkeypatch.setattr("core.netsafe._soft_resolve", lambda host, port: ["93.184.216.34"], raising=False)
    r1 = rental.check(session, "https://www.airbnb.com/rooms/real1", transport=t, country_hint="GR", geocode=False)
    assert rental.labelled_registration('{"htmlText":"1381481","x":null},"title":"Registration Details"') == "1381481"
    assert r1["verdict"] == "no_red_flags" and r1["registration"]["status"] == "ok"
    # the scam listing reuses the same photo as the real one on a look-alike site
    imgs["a.jpg"] = imgs["b.jpg"]
    r2 = rental.check(session, "https://airbnb-rooms-secure.test/scam/77", transport=t, country_hint="GR", geocode=False)
    codes = {x["code"] for x in r2["reasons"]}
    assert r2["verdict"] == "likely_scam" and {"RC00", "RC01", "RC04", "RC05"} <= codes
    assert next(x for x in r2["reasons"] if x["code"] == "RC00")["level"] == "bad"  # imitates airbnb


def test_registration_formats():
    from engines.rental import registrations, registration_verdict
    assert registrations("Licencia HUTB-012345")[0]["country"] == "ES"
    from engines.rental import platform_of
    assert platform_of("https://www.airbnb.gr/rooms/1")[0] == "airbnb" and platform_of("https://airbnb-rooms.example/x")[0] is None
    assert registrations("CIN IT058091C2ABCDE123")[0]["country"] == "IT"
    assert registrations("Registo 12345/AL")[0]["country"] == "PT"
    assert registration_verdict("GR", [], "Αριθμός ΑΜΑ: 123")[0] == "invalid"


def test_cog_range_reader(monkeypatch, tmp_path):
    import rasterio
    from rasterio.transform import from_origin
    from engines.sat import cog
    arr = (np.arange(256 * 256, dtype="uint16").reshape(256, 256) % 5000) + 1
    p = tmp_path / "t.tif"
    with rasterio.open(p, "w", driver="GTiff", width=256, height=256, count=1, dtype="uint16", crs="EPSG:32634",
                       transform=from_origin(700000, 4230000, 10, 10), tiled=True, blockxsize=128, blockysize=128) as ds:
        ds.write(arr, 1)
    data = p.read_bytes()

    def h(req):
        a, b = req.headers["range"].split("=")[1].split("-")
        a, b = int(a), min(int(b), len(data) - 1)
        return httpx.Response(206, content=data[a:b + 1], headers={"content-range": f"bytes {a}-{b}/{len(data)}"})
    monkeypatch.setattr(cog, "_client", lambda: httpx.Client(transport=httpx.MockTransport(h)))
    from pyproj import Transformer
    lon, lat = Transformer.from_crs("EPSG:32634", "EPSG:4326", always_xy=True).transform(701280, 4228720)
    a, meta = cog.read_window("https://example.test/t.tif", lon, lat, 50)
    assert meta["res"] == 10 and a.shape == (10, 10)
    assert int(a.data[5, 5]) == int(arr[128, 128])


def test_place_api(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from core import config, db
    from tests.test_api import _reviewer
    url = f"sqlite:///{tmp_path / 'api.db'}"
    db.init_db(url)
    from web import app as appmod
    from web.deps import get_session

    def _s():
        s = db.make_session(url)
        try:
            yield s
            s.commit()
        finally:
            s.close()
    appmod.app.dependency_overrides[get_session] = _s
    c = TestClient(appmod.app)
    try:
        assert c.get("/tools/rental-check").status_code == 200 and c.get("/tools/plot-watch").status_code == 200
        assert c.post("/api/rental/check", json={"url": "http://127.0.0.1/admin"}).status_code == 400
        poly = {"type": "Polygon", "coordinates": [[[23.9, 38.2], [23.905, 38.2], [23.905, 38.205], [23.9, 38.205], [23.9, 38.2]]]}
        assert c.post("/api/plots", json={"geojson": poly}).status_code == 401
        tok = _reviewer(url, "plotter")
        r = c.post("/api/plots", json={"name": "grove", "geojson": poly}, headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 200 and r.json()["area_ha"] > 15
        assert c.get("/api/plots", headers={"Authorization": f"Bearer {tok}"}).json()[0]["name"] == "grove"
    finally:
        appmod.app.dependency_overrides.clear()
    assert config is not None
