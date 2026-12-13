"""T14: decision-to-payment much faster than the buyer's normal (robust z < -3)."""
from collections import defaultdict

import numpy as np

from detectors._frame import docs, frame
from detectors.base import Detector, fingerprint, register


@register
class T14SpeedAnomaly(Detector):
    id, family, version = "T14", "T", "1.0"
    record_types = {"payment"}
    description = "Paid unusually fast compared with this buyer's other payments"
    innocent_reasons = ["Urgent invoice with a legal deadline", "Advance payment clause"]

    def run(self, session, ctx):
        by = defaultdict(list)
        for p in frame(session, ctx)["payments"]:
            if p["date"] and p["decision"] and p["date"] >= p["decision"]:
                by[p["payer"]].append((p, (p["date"] - p["decision"]).days))
        for payer, items in by.items():
            if len(items) < 10:
                continue
            d = np.array([x for _, x in items], dtype=float)
            med = float(np.median(d))
            mad = float(np.median(np.abs(d - med))) * 1.4826 or 1.0
            for p, x in items:
                z = (x - med) / mad
                if z < -3 and x <= med / 4:
                    yield {"fingerprint": fingerprint(p["id"]), "entity_ids": [payer, p["payee"]], "refs": {"payment": p["id"]},
                           "strength": 0.3, "value_eur": p["amount"], "event_date": p["date"],
                           "metrics": {"days": x, "robust_z": round(z, 2)}, "baseline": {"buyer_median_days": med, "n": len(items)},
                           "evidence_doc_ids": docs(p["doc"]),
                           "summary": f"Paid {x} days after approval; this buyer usually takes {med:.0f}"}
