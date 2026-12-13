"""T06: value inflated after award: final/initial > 1.2, or 3+ amendments."""
from detectors._frame import docs, frame
from detectors.base import Detector, fingerprint, register


@register
class T06ValueInflated(Detector):
    id, family, version = "T06", "T", "1.0"
    record_types = {"contract", "amendment"}
    description = "Contract grew a lot after it was awarded"
    innocent_reasons = ["Genuine change of scope approved by the authority", "Price indexation"]

    def run(self, session, ctx):
        for c in frame(session, ctx)["contracts"]:
            r = (c["v1"] / c["v0"]) if c["v0"] and c["v1"] else 1.0
            if r > 1.2 or c["amendments"] >= 3:
                s = 0.4 + min(0.4, max(0, r - 1.2) * 0.8) + (0.1 if c["amendments"] >= 3 else 0)
                yield {"fingerprint": fingerprint(c["id"]), "entity_ids": [c["buyer"], c["supplier"]], "refs": {"contract": c["id"]},
                       "strength": round(min(0.8, s), 2), "value_eur": c["v1"], "event_date": c["award"],
                       "metrics": {"growth": round(r, 2), "initial": c["v0"], "final": c["v1"], "amendments": c["amendments"]},
                       "evidence_doc_ids": docs(c["doc"]),
                       "summary": f"Contract grew {r - 1:.0%} after award" + (f" through {c['amendments']} amendments" if c["amendments"] else "")}
