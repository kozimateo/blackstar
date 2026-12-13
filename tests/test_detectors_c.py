"""Every C detector against the synthetic dataset: it must catch its planted pattern."""
import pytest

from core.models import Flag
from core.pipeline import load_detectors
from detectors.base import run_detectors


@pytest.fixture()
def flagged(session, synth):
    load_detectors()
    from core.resolve import resolve
    resolve(session)
    run_detectors(session, ids=[f"C{i:02d}" for i in range(1, 12)])
    by = {}
    for f in session.query(Flag):
        by.setdefault(f.detector_id, []).append(f)
    return by, synth


def _cl(session, eid):
    from core.models import Entity
    return session.get(Entity, eid).cluster_id


def test_c01_brand_new(flagged, session):
    by, T = flagged
    f = [x for x in by["C01"] if x.refs["contract"] == T["brand_new"][0]]
    assert f and f[0].strength == 0.7 and f[0].metrics["age_days_at_award"] < 90


def test_c02_website_after_tender(flagged):
    by, T = flagged
    assert any(f.refs["contract"] == T["c02"] for f in by["C02"])


def test_c03_fake_competitors(flagged, session):
    by, T = flagged
    tid, f1, f2 = T["fake_competitors"]
    hits = [f for f in by["C03"] if f.refs["tender"] == tid]
    assert hits and set(hits[0].metrics["shared"]) >= {"director/owner", "address", "phone"} and hits[0].strength >= 0.8
    assert set(hits[0].entity_ids) == {_cl(session, f1), _cl(session, f2)}
    # no C03 on ordinary tenders with unrelated bidders
    assert all(set(f.metrics["shared"]) for f in by["C03"]) and len(by["C03"]) <= 3


def test_c04_mass_address(flagged):
    by, T = flagged
    assert any(f.metrics["companies_at_address"] == 25 for f in by["C04"])


def test_c05_offshore_owner(flagged, session):
    by, T = flagged
    f = [x for x in by["C05"] if _cl(session, T["c05"][1]) in x.entity_ids]
    assert f and "VG" in f[0].summary and f[0].strength >= 0.6


def test_c06_sanctioned_director(flagged, session):
    by, T = flagged
    f = [x for x in by["C06"] if _cl(session, T["c06"][1]) in x.entity_ids]
    assert f and f[0].strength == 0.9 and f[0].metrics["who"] == "a director"


def test_c07_tiny_company(flagged, session):
    by, T = flagged
    assert any(T["tiny_huge"][0] in f.entity_ids or _cl(session, T["tiny_huge"][0]) in f.entity_ids for f in by["C07"])


def test_c08_dormant_revival(flagged):
    by, T = flagged
    assert any(f.refs["contract"] == T["c08"] and f.metrics["gap_days"] > 730 for f in by["C08"])


def test_c09_phoenix(flagged, session):
    by, T = flagged
    f = [x for x in by["C09"] if _cl(session, T["c09"][1]) in x.entity_ids]
    assert f and f[0].metrics["old_company"] == "Chreokopimeni AE"


def test_c10_wrong_sector(flagged):
    by, T = flagged
    refs = {f.refs["contract"] for f in by["C10"]}
    assert T["c10"] in refs and T["c10_ok"] not in refs


def test_c11_director_carousel(flagged, session):
    by, T = flagged
    f = [x for x in by["C11"] if _cl(session, T["c11"][2]) in x.entity_ids]
    assert f and f[0].metrics["companies"] == 12 and f[0].metrics["max_same_day_incorporations"] == 3
