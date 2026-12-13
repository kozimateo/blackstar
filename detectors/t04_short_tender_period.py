"""T04: short tender period: deadline - publication below the legal minimum, or below the 10th percentile."""
from collections import defaultdict

from detectors._calendar import cfg
from detectors._frame import frame, pct
from detectors.base import Detector, fingerprint, register


@register
class T04ShortTenderPeriod(Detector):
    id, family, version = "T04", "T", "1.0"
    record_types = {"tender"}
    description = "Too little time for bidders to prepare"
    innocent_reasons = ["Framework call-offs", "Accelerated procedure with a documented reason"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        mins = cfg()["min_tender_days"]
        days = defaultdict(list)
        ts = [t for t in F["tenders"].values() if t["pub"] and t["deadline"] and t["proc"] not in ("direct",)]
        for t in ts:
            days[(t["cpv"] or "")[:2]].append((t["deadline"] - t["pub"]).days)
        p10 = {k: pct(v, 10) for k, v in days.items() if len(v) >= 20}
        for t in ts:
            d = (t["deadline"] - t["pub"]).days
            if d < 1:
                continue  # deadline on/before publication: a data error (wrong lot or notice), not a short period
            legal = mins["accelerated"] if t["urgency"] else mins.get(t["proc"] or "*", mins["*"])
            low = p10.get((t["cpv"] or "")[:2])
            if d < legal or (low is not None and d < low and d < 15):
                yield {"fingerprint": fingerprint(t["id"]), "entity_ids": [t["buyer"]], "refs": {"tender": t["id"]},
                       "strength": 0.7 if d < legal / 2 else 0.5 if d < legal else 0.4, "value_eur": t["value"], "event_date": t["pub"],
                       "metrics": {"days": d, "legal_minimum": legal}, "baseline": {"p10_days_same_cpv": low},
                       "evidence_doc_ids": [t["doc"]] if t["doc"] else [],
                       "summary": f"Bidders had only {d} days to respond (legal minimum {legal})"}
