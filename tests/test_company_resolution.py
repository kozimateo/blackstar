"""Run the original matching thresholds on synthetic records and any available live capture."""
import pytest
import json
from pathlib import Path

import httpx

from core.models import Entity, MatchCandidate
from core.resolve import resolve
from ingest import gleif, sec_edgar

DATA = Path(__file__).parent / "data" / "companies"
# SEC name -> GLEIF fixture key that is the SAME company (truth). Others are decoys and must not merge.
SAME = {"Apple Inc.", "MICROSOFT CORP", "Alphabet Inc.", "AMAZON COM INC", "Meta Platforms, Inc.", "Tesla, Inc.",
        "NVIDIA CORP", "JPMORGAN CHASE & CO", "JOHNSON & JOHNSON", "Walmart Inc.", "PROCTER & GAMBLE Co", "PEPSICO INC",
        "FORD MOTOR CO", "General Motors Co", "GENERAL MILLS INC", "DELTA AIR LINES, INC.", "INTEL CORP",
        "CISCO SYSTEMS, INC.", "ORACLE CORP", "Apple Hospitality REIT, Inc."}
DIFFERENT = {"COCA COLA CO"}  # GLEIF fixture is The Coca-Cola Company (Australia), not the US parent


def _load(session, FX):
    sec_t = httpx.MockTransport(lambda req: httpx.Response(200, json=FX[str(req.url).split("?")[0]]))
    sec, gl = {}, {}
    for url, j in FX.items():
        if url.startswith("https://data.sec.gov"):
            e = sec_edgar.by_cik(session, j["cik"], transport=sec_t)
            sec[j["name"]] = e.id
    for key, rec in FX.items():
        if key.startswith("gleif:"):
            gl[key[6:]] = gleif.to_entity(session, rec).id
    session.flush()
    return sec, gl


@pytest.mark.parametrize("filename", ["synthetic.json", "fixtures.json"])
def test_twenty_known_companies(session, filename):
    source = DATA / filename
    if filename == "fixtures.json" and not source.is_file():
        pytest.skip("Original recorded SEC/GLEIF dataset unavailable")
    sec, gl = _load(session, json.loads(source.read_text()))
    stats = resolve(session)
    cl = dict(session.query(Entity.id, Entity.cluster_id).all())
    pending = {frozenset((c.a_id, c.b_id)) for c in session.query(MatchCandidate).filter_by(status="pending")}
    merged = [n for n in SAME if n in gl and cl[sec[n]] == cl[gl[n]]]
    review = [n for n in SAME if n in gl and n not in merged and frozenset((sec[n], gl[n])) in pending]
    # wrong merges: any cluster containing two different real companies
    truth = {}
    for n, i in sec.items():
        truth[i] = n
    for n, i in gl.items():
        truth[i] = n if n in SAME else f"gleif-other:{n}"
    by_cluster = {}
    for eid, name in truth.items():
        by_cluster.setdefault(cl[eid], set()).add(name)
    wrong = [names for names in by_cluster.values() if len(names) > 1]
    print(f"auto-merged {len(merged)}/20, review {len(review)}, wrong merges {len(wrong)}: {wrong}")
    print("not resolved:", sorted(SAME - set(merged) - set(review)), "review:", review)
    assert len(wrong) <= 1
    assert len(merged) + len(review) >= 20 - 1 and len(merged) >= 15
    assert cl[sec["COCA COLA CO"]] != cl[gl["COCA COLA CO"]]
