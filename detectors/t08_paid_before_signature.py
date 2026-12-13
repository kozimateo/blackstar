"""T08: paid before the contract was signed, or before the spending decision."""
from detectors._frame import docs, frame
from detectors.base import Detector, fingerprint, register


@register
class T08PaidBeforeSignature(Detector):
    id, family, version = "T08", "T", "1.0"
    record_types = {"payment", "contract"}
    description = "Money paid before the contract signature or before the approving decision"
    innocent_reasons = ["Data-entry error in the date (check the source document)", "Legal advance payment clause"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cmap = {c["id"]: c for c in F["contracts"]}
        for p in F["payments"]:
            if not p["date"]:
                continue
            c = cmap.get(p["contract"])
            ref, when = None, None
            if c and (c["sign"] or c["decision"]) and p["date"] < (c["sign"] or c["decision"]):
                ref, when = ("signature" if c["sign"] else "award decision"), (c["sign"] or c["decision"])
            elif p["decision"] and p["date"] < p["decision"]:
                ref, when = "spending approval", p["decision"]
            if ref:
                days = (when - p["date"]).days
                yield {"fingerprint": fingerprint(p["id"]), "entity_ids": [p["payer"], p["payee"]],
                       "refs": {"payment": p["id"], "contract": p["contract"]}, "strength": 0.8, "value_eur": p["amount"],
                       "event_date": p["date"], "metrics": {"paid": str(p["date"]), ref.replace(" ", "_"): str(when), "days_early": days},
                       "evidence_doc_ids": docs(p["doc"], c["doc"] if c else None),
                       "summary": f"Paid {days} days before the {ref}"}
