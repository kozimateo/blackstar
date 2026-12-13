"""T, N, X detectors against the synthetic dataset (planted patterns), one test per detector."""
import pytest

from core.models import Entity, Flag
from core.pipeline import load_detectors
from detectors.base import run_detectors

IDS = [f"T{i:02d}" for i in range(1, 15)] + [f"N{i:02d}" for i in range(1, 6)] + [f"X{i:02d}" for i in range(1, 6)]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    from core.db import init_db, make_session
    from core.resolve import resolve
    from tests.synthetic import build
    url = f"sqlite:///{tmp_path_factory.mktemp('tnx') / 'w.db'}"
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


def refs(fl, key):
    out = set()
    for f in fl:
        v = (f.refs or {}).get(key)
        out |= set(v) if isinstance(v, list) else {v}
    return out


def test_every_detector_ran(world):
    _, _, _, counts = world
    assert set(IDS) <= set(counts)


def test_t01_single_bid_buyer(world):
    s, T, by, _ = world
    zeta = cl(s, T["single_bid_buyer"])
    hits = [f for f in by["T01"] if zeta in f.entity_ids]
    assert len(hits) >= 20 and all(f.strength == 0.7 for f in hits)


def test_t02_direct_award_share(world):
    s, T, by, _ = world
    assert any(cl(s, T["t02_buyer"]) in f.entity_ids and f.metrics.get("non_open_share", 0) > 0.8 for f in by["T02"])


def test_t03_split(world):
    s, T, by, _ = world
    assert set(T["split"]) <= refs(by["T03"], "contracts")


def test_t04_short_deadline(world):
    s, T, by, _ = world
    assert set(T["short_deadline"]) <= refs(by["T04"], "tender")


def test_t05_price_outlier(world):
    s, T, by, _ = world
    assert set(T["price_outlier"]) <= refs(by["T05"], "contract")


def test_t06_inflated(world):
    s, T, by, _ = world
    f = [x for x in by["T06"] if x.refs["contract"] in T["inflated"]]
    assert f and f[0].metrics["amendments"] == 3 and f[0].strength >= 0.7


def test_t07_before_election(world):
    s, T, by, _ = world
    f = [x for x in by["T07"] if x.refs["contract"] == T["t07"]]
    assert f and "election" in f[0].summary and f[0].strength == 0.4


def test_t08_paid_before_signature(world):
    s, T, by, _ = world
    assert set(T["paid_before_sign"]) <= refs(by["T08"], "contract")


def test_t09_lock_in(world):
    s, T, by, _ = world
    buyer, sup = T["lockin"]
    assert any({cl(s, buyer), cl(s, sup)} <= set(f.entity_ids) and f.metrics["share"] > 0.5 for f in by["T09"])


def test_t10_cartel(world):
    s, T, by, _ = world
    cartel = {cl(s, x) for x in T["cartel"]}
    assert any(cartel <= set(f.entity_ids) and f.metrics["median_losing_cv"] < 0.02 for f in by["T10"])


def test_t11_near_estimate(world):
    s, T, by, _ = world
    assert set(T["near_estimate"]) <= refs(by["T11"], "contracts")


def test_t12_brand_in_spec(world):
    s, T, by, _ = world
    f = [x for x in by["T12"] if x.refs["tender"] == T["t12"]]
    assert f and set(f[0].metrics["brands"]) >= {"cisco", "microsoft"}


def test_t13_missing_winner(world):
    s, T, by, _ = world
    f = [x for x in by["T13"] if x.refs["contract"] == T["t13"]]
    assert f and "winner" in f[0].metrics["missing"]


def test_t14_fast_payment(world):
    s, T, by, _ = world
    assert T["t14"] in refs(by["T14"], "payment")


def test_n01_bidder_club(world):
    s, T, by, _ = world
    cartel = {cl(s, x) for x in T["cartel"]}
    assert any(cartel <= set(f.entity_ids) for f in by.get("N01", []))


def test_n02_linked_firms(world):
    s, T, by, _ = world
    _, f1, f2 = T["fake_competitors"]
    assert any({cl(s, f1), cl(s, f2)} <= set(f.entity_ids) for f in by["N02"])


def test_n03_cycle(world):
    s, T, by, _ = world
    assert any(set(f.entity_ids) == {cl(s, x) for x in T["ownership_cycle"]} for f in by["N03"])


def test_n04_path_to_power(world):
    s, T, by, _ = world
    link = T["politician_link"]
    f = [x for x in by["N04"] if {cl(s, link["person"]), cl(s, link["company"])} <= set(x.entity_ids)]
    assert f and f[0].metrics["hops"] == 2 and f[0].metrics["wins_from_own_body"] == 1 and f[0].strength == 0.6


def test_n05_sudden_centrality(world):
    s, T, by, _ = world
    assert any(cl(s, T["n05"]) in f.entity_ids and f.metrics["buyers_now"] == 5 for f in by["N05"])


def test_x01_benford_and_x02_round(world):
    s, T, by, _ = world
    k = cl(s, T["x01_buyer"])
    assert any(k in f.entity_ids for f in by["X01"])
    assert any(k in f.entity_ids and f.metrics["round_share"] >= 0.6 for f in by["X02"])


def test_x03_spike(world):
    s, T, by, _ = world
    assert any(f.metrics["month"] == "2022-08" for f in by["X03"])


def test_x04_isolation_forest_flags_about_1_percent(world):
    s, T, by, _ = world
    from core.models import Contract
    n = s.query(Contract).count()
    assert 0 < len(by["X04"]) <= 0.02 * n + 2


def test_x05_behaviour_change_with_new_head(world):
    s, T, by, _ = world
    f = [x for x in by["X05"] if cl(s, T["x05_buyer"]) in x.entity_ids]
    assert f and f[0].metrics["new_head"] == "mayor" and f[0].strength == 0.5


def test_x_family_alone_never_reaches_high(world):
    from core.scoring import score, tier
    sc, fams = score([{"detector_id": "X01", "family": "X", "strength": 0.2}, {"detector_id": "X03", "family": "X", "strength": 0.4}])
    assert tier(sc, fams) in ("low", "watch")
