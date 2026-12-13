"""T09: buyer-supplier lock-in: one supplier takes > 50% of a buyer's spend in a CPV division over 3 years."""
from collections import defaultdict
from datetime import date, timedelta

from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class T09LockIn(Detector):
    id, family, version = "T09", "T", "1.0"
    record_types = {"contract"}
    description = "One supplier gets most of a buyer's spending in a sector"
    innocent_reasons = ["Sole supplier of a proprietary system", "Exclusive rights"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        last = max((c["award"] for c in F["contracts"] if c["award"]), default=date.today())
        since = last - timedelta(days=3 * 365)
        spend = defaultdict(lambda: defaultdict(float))
        count = defaultdict(lambda: defaultdict(int))
        for c in F["contracts"]:
            if c["award"] and c["award"] >= since and c["value"] and c["supplier"] is not None and c["cpv"]:
                k = (c["buyer"], c["cpv"][:2])
                spend[k][c["supplier"]] += c["value"]
                count[k][c["supplier"]] += 1
        for (buyer, cpv2), sups in spend.items():
            total = sum(sups.values())
            if total < 100_000 or sum(count[(buyer, cpv2)].values()) < 5 or len(sups) < 2:
                continue
            top, v = max(sups.items(), key=lambda x: x[1])
            share = v / total
            hhi = sum((x / total) ** 2 for x in sups.values())
            if share > 0.5 and count[(buyer, cpv2)][top] >= 3:
                yield {"fingerprint": fingerprint(buyer, cpv2, top), "entity_ids": [buyer, top], "strength": round(min(0.7, 0.4 + 0.6 * (share - 0.5)), 2),
                       "value_eur": v, "event_date": last, "metrics": {"share": round(share, 3), "hhi": round(hhi, 3), "cpv_division": cpv2,
                                                                       "supplier_eur": round(v, 2), "total_eur": round(total, 2)},
                       "summary": f"One supplier received {share:.0%} of this buyer's CPV {cpv2} spending over 3 years"}
