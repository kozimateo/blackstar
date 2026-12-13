"""P detectors (people in power) against synthetic plants, plus a negative check for each."""
import pytest

from core.models import Entity, Flag
from core.pipeline import load_detectors
from detectors.base import run_detectors

IDS = [f"P{i:02d}" for i in range(1, 10)]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    from core.db import init_db, make_session
    from core.resolve import resolve
    from tests.synthetic import build
    url = f"sqlite:///{tmp_path_factory.mktemp('p') / 'w.db'}"
    init_db(url)
    s = make_session(url)
    T = build(s)
    s.commit()
    resolve(s)
    load_detectors()
    counts = run_detectors(s, ids=IDS)
    s.commit()
    by = {}
    for f in s.query(Flag):
        by.setdefault(f.detector_id, []).append(f)
    yield s, T, by, counts
    s.close()


def cl(s, eid):
    return s.get(Entity, eid).cluster_id


def test_all_ran(world):
    assert set(IDS) <= set(world[3])


def test_p01_relative_firm(world):
    s, T, by, _ = world
    link = T["politician_link"]
    hits = [f for f in by["P01"] if cl(s, link["person"]) in f.entity_ids and cl(s, link["company"]) in f.entity_ids]
    assert hits and hits[0].metrics["through_declared_relative"] and link["contract"] in hits[0].refs["contracts"]


def test_p02_wealth_gap(world):
    s, T, by, _ = world
    f = [x for x in by["P02"] if cl(s, T["people"]["p02"]) in x.entity_ids]
    assert f and f[0].metrics["gap_eur"] > 500000 and f[0].strength == 0.8
    assert len(by["P02"]) == 1  # the mayor with one declaration is not flagged


def test_p03_trade_before_hearing(world):
    s, T, by, _ = world
    tr, ev = T["people"]["p03"]
    assert [f for f in by["P03"] if f.refs == {"trade": tr, "event": ev}]
    assert len(by["P03"]) == 1  # the unrelated tech sale is not flagged


def test_p04_revolving_door(world):
    s, T, by, _ = world
    dg, comp = T["people"]["p04"]
    f = [x for x in by["P04"] if cl(s, dg) in x.entity_ids and cl(s, comp) in x.entity_ids]
    assert f and f[0].metrics["months"] == 8


def test_p05_conflicted_vote(world):
    s, T, by, _ = world
    mp, bill = T["people"]["p05"]
    assert [f["bill"] for f in [x.refs for x in by["P05"]]] == [bill]


def test_p06_lobby_then_award(world):
    s, T, by, _ = world
    f = [x for x in by["P06"] if x.refs["meeting"] == T["people"]["p06"]]
    assert f and f[0].strength == 0.7 and f[0].metrics["awards"] == 1


def test_p07_relative_paid(world):
    s, T, by, _ = world
    m, sole = T["people"]["p07"]
    assert [f for f in by["P07"] if cl(s, m) in f.entity_ids and cl(s, sole) in f.entity_ids]


def test_p08_missing_and_late(world):
    s, T, by, _ = world
    late = cl(s, T["people"]["p08"])
    kinds = sorted((f.metrics["year"], "filed" in f.metrics) for f in by["P08"] if late in f.entity_ids)
    assert kinds == [(2022, True), (2023, False), (2024, False)]


def test_p09_donor(world):
    s, T, by, _ = world
    donor, minister = T["people"]["p09"]
    f = [x for x in by["P09"] if cl(s, donor) in x.entity_ids and cl(s, minister) in x.entity_ids]
    assert f and f[0].metrics["donated"] == 20000
