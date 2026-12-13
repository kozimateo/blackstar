"""T02: non-open procedures (direct/negotiated), buyer share above the country 90th percentile; urgency use."""
from collections import defaultdict

from detectors._frame import frame, pct
from detectors.base import Detector, fingerprint, register

NON_OPEN = {"direct", "negotiated"}


@register
class T02NonOpen(Detector):
    id, family, version = "T02", "T", "1.0"
    record_types = {"tender", "contract"}
    description = "Buyer awards an unusually high share of value without open competition, or uses 'urgency'"
    innocent_reasons = ["Real emergencies (check the disaster feed for that date and area)", "Legal exclusive rights"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        tot, non = defaultdict(float), defaultdict(float)
        rows, n_all = defaultdict(list), defaultdict(int)
        for c in F["contracts"]:
            if not c["value"] or c["buyer"] is None:
                continue
            k = (c["country"], c["buyer"])
            tot[k] += c["value"]
            n_all[k] += 1
            if c["proc"] in NON_OPEN:
                non[k] += c["value"]
                rows[k].append(c)
        shares = {k: non[k] / tot[k] for k in tot if tot[k] > 0 and n_all[k] >= 5}
        by_cc = defaultdict(list)
        for (cc, _), s in shares.items():
            by_cc[cc].append(s)
        p90 = {cc: pct(v, 90) for cc, v in by_cc.items() if len(v) >= 5}
        for k, s in shares.items():
            cc, buyer = k
            if cc in p90 and s > p90[cc] and s >= 0.5:
                top = sorted(rows[k], key=lambda c: -(c["value"] or 0))[:5]
                yield {"fingerprint": fingerprint("share", buyer), "entity_ids": [buyer], "strength": 0.5 if s > 0.8 else 0.4,
                       "value_eur": non[k], "event_date": max((c["award"] for c in rows[k] if c["award"]), default=None),
                       "metrics": {"non_open_share": round(s, 3), "non_open_eur": round(non[k], 2), "total_eur": round(tot[k], 2),
                                   "largest": [c["id"] for c in top]},
                       "baseline": {"country_p90_share": round(p90[cc], 3)}, "evidence_doc_ids": [c["doc"] for c in top if c["doc"]],
                       "summary": f"{s:.0%} of this buyer's spending went without open competition (country top 10% starts at {p90[cc]:.0%})"}
        for t in F["tenders"].values():
            if t["urgency"]:
                yield {"fingerprint": fingerprint("urgency", t["id"]), "entity_ids": [t["buyer"]], "refs": {"tender": t["id"]},
                       "strength": 0.3, "value_eur": t["value"], "event_date": t["pub"], "metrics": {"urgency": True},
                       "evidence_doc_ids": [t["doc"]] if t["doc"] else [],
                       "summary": "Tender run under the accelerated 'urgency' procedure"}
