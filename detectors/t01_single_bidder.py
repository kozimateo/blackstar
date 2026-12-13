"""T01: single bidder in a competitive procedure (spec §5)."""
from collections import defaultdict

from detectors._frame import COMPETITIVE, docs, frame, pct
from detectors.base import Detector, fingerprint, register


@register
class T01SingleBidder(Detector):
    id, family, version = "T01", "T", "1.0"
    record_types = {"tender", "contract"}
    description = "Only one bid in a competitive procedure; stronger when the buyer's single-bid rate is in the top 10%"
    innocent_reasons = ["Niche market with few suppliers", "Small towns far from suppliers", "Short-notice framework call-off"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        comp = [c for c in F["contracts"] if c["proc"] in COMPETITIVE and c["proc"] is not None and c["n_bidders"] is not None]
        by_buyer = defaultdict(list)
        for c in comp:
            by_buyer[(c["country"], c["buyer"])].append(c)
        rates = {k: sum(c["n_bidders"] == 1 for c in v) / len(v) for k, v in by_buyer.items() if len(v) >= 5}
        p90 = {}
        for (cc, _), r in rates.items():
            p90.setdefault(cc, []).append(r)
        p90 = {cc: pct(v, 90) for cc, v in p90.items()}
        for c in comp:
            if c["n_bidders"] != 1:
                continue
            rate = rates.get((c["country"], c["buyer"]))
            high = rate is not None and p90.get(c["country"]) is not None and rate >= p90[c["country"]] and rate > 0.3
            yield {"fingerprint": fingerprint(c["id"]), "entity_ids": [c["buyer"], c["supplier"]], "refs": {"contract": c["id"]},
                   "strength": 0.7 if high else 0.4, "value_eur": c["value"], "event_date": c["award"],
                   "metrics": {"n_bidders": 1, "buyer_single_bid_rate": round(rate, 2) if rate is not None else None},
                   "baseline": {"country_p90_single_bid_rate": round(p90.get(c["country"]) or 0, 2)},
                   "evidence_doc_ids": docs(c["doc"]),
                   "summary": "Only one bid in a competitive tender" + (f"; this buyer gets single bids {rate:.0%} of the time" if high else "")}
