"""Power Map: profile (public role only), M11 two-person reveal, page gate, corrections, audit, ingest parsers."""
import pytest
from fastapi.testclient import TestClient

from tests.test_api import _reviewer


@pytest.fixture()
def world(tmp_path, monkeypatch):
    from core import config, db
    from core.resolve import resolve
    from tests.synthetic import build
    url = f"sqlite:///{tmp_path / 'p.db'}"
    monkeypatch.setattr(config, "DATABASE_URL", url)
    db.init_db(url)
    s = db.make_session(url)
    T = build(s)
    s.commit()
    resolve(s)
    from core.pipeline import load_detectors
    from detectors.base import run_detectors
    load_detectors()
    run_detectors(s, ids=[f"P{i:02d}" for i in range(1, 10)])
    s.commit()
    from web import app as appmod
    from web.deps import get_session

    def _s():
        x = db.make_session(url)
        try:
            yield x
            x.commit()
        finally:
            x.close()
    appmod.app.dependency_overrides[get_session] = _s
    c = TestClient(appmod.app)
    yield s, T, c, url
    appmod.app.dependency_overrides.clear()
    s.close()


def cl(s, eid):
    from core.models import Entity
    return s.get(Entity, eid).cluster_id


def test_profile_public_role_only(world):
    from engines.power.profile import person_profile
    s, T, _, _ = world
    p = person_profile(s, cl(s, T["politician_link"]["person"]))
    assert p["positions"][0]["role"] == "mayor"
    assert "dob" not in p["attrs"] and "1970" not in str(p)
    assert any(f["detector"] == "P01" for f in p["flags"]) and all("innocent" in f for f in p["flags"])
    rel = p["circle"]["declared_relatives"][0]
    assert rel["hidden"] and rel["name"] is None and "Maria" not in str(p)


def test_relative_needs_two_reviewers(world):
    from engines.power import circle
    from engines.power.profile import person_profile
    s, T, _, _ = world
    pid = cl(s, T["politician_link"]["person"])
    rid = person_profile(s, pid)["circle"]["declared_relatives"][0]["relation_id"]
    assert circle.approve(s, rid, "alice") is False
    assert circle.approve(s, rid, "alice") is False  # same reviewer twice doesn't count
    assert circle.approve(s, rid, "bob") is True
    assert person_profile(s, pid)["circle"]["declared_relatives"][0]["name"] == "Maria Dimarchou"


def test_pages_private_until_public_flag(world, monkeypatch):
    from core import config
    s, T, c, url = world
    pid = cl(s, T["people"]["p02"])
    assert c.get(f"/api/power/person/{pid}").status_code == 401
    tok = _reviewer(url, "carol")
    r = c.get(f"/api/power/person/{pid}", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200 and r.json()["declarations"][0]["year"] == 2023
    monkeypatch.setattr(config, "get", lambda k, d=None: "1" if k == "POWER_PUBLIC" else d)
    assert c.get(f"/api/power/person/{pid}").status_code == 200
    assert c.get("/power/person/1").status_code == 200


def test_search_and_correction(world):
    from core.db import make_session
    from core.models import CorrectionRequest
    s, T, c, url = world
    tok = _reviewer(url, "dan")
    r = c.get("/api/power/search?q=Ploutos", headers={"Authorization": f"Bearer {tok}"}).json()
    assert r and r[0]["name"] == "Kostas Ploutos"
    ok = c.post("/api/power/correction", json={"kind": "reply", "subject": r[0]["id"], "section": "declarations",
                                               "message": "The 2023 increase is an inherited flat, declared in 2024."})
    assert ok.status_code == 200
    assert c.post("/api/power/correction", json={"kind": "spam", "message": "x" * 20}).status_code == 422
    x = make_session(url)
    assert x.query(CorrectionRequest).one().kind == "reply"


def test_m10_money_moves(world):
    from engines.power.profile import person_profile
    s, T, _, _ = world
    from core.models import Trade
    p = person_profile(s, cl(s, s.get(Trade, T["people"]["p03"][0]).person_id))
    mm = p["money_moves"]
    drone = [t for t in mm if t["ticker"] == "DRNX"][0]
    assert drone["owner"] == "spouse" and drone["events_after"] and drone["flag"]


def test_person_audit_sheet(world, tmp_path, monkeypatch):
    from core import config
    from engines.power.audit import sample
    s, *_ = world
    monkeypatch.setattr(config, "get", lambda k, d=None: str(tmp_path) if k == "SUITE_REPO" else d)
    path = sample(s, n=200, seed=1)
    txt = open(path).read()
    assert "verdict (ok/wrong)" in txt and (tmp_path / "docs" / "reports").exists()


def test_ptr_parser():
    from ingest.stock_act import parse_ptr_text
    t = parse_ptr_text("SP Microsoft Corporation - Common Stock (MSFT) [ST] P 01/14/2025 01/20/2025 $1,001 - $15,000\n"
                       "Apple Inc. (AAPL) [ST] S (partial) 02/03/2025 02/10/2025 $15,001 - $50,000")
    assert [(x["owner"], x["ticker"], x["kind"], x["max"]) for x in t] == [("spouse", "MSFT", "purchase", 15000.0),
                                                                          ("self", "AAPL", "sale_partial", 50000.0)]


def test_gr_declaration_parser():
    from ingest.declarations_gr import parse_text
    d = parse_text("Συνολικό εισόδημα: 54.321,10 € ... Καταθέσεις σε τράπεζες 12.000,00 € και υπόλοιπο 3.500 €\n"
                   "Σύζυγος: Ελένη Παπαδοπούλου")
    assert d == {"income": 54321.10, "deposits": 15500.0, "spouse": "Ελένη Παπαδοπούλου"}
