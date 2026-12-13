"""T05: price outlier: robust z-score of log value vs similar contracts (CPV-4 x country x year), z > 3."""
from collections import defaultdict

from detectors._frame import docs, frame, robust_z, year
from detectors.base import Detector, fingerprint, register


@register
class T05PriceOutlier(Detector):
    id, family, version = "T05", "T", "1.0"
    record_types = {"contract"}
    description = "Much more expensive than similar contracts"
    innocent_reasons = ["Different specification or quantity (no unit prices yet)", "Multi-year contract"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        groups = defaultdict(list)
        for c in F["contracts"]:
            if c["value"] and c["cpv"]:
                groups[(c["cpv"][:4], c["country"], year(c["award"]))].append(c)
        for key, cs in groups.items():
            if len(cs) < 15:
                continue
            vals = [c["value"] for c in cs]
            for c in cs:
                z, med, mad = robust_z(c["value"], vals)
                if z is not None and z > 3:
                    yield {"fingerprint": fingerprint(c["id"]), "entity_ids": [c["buyer"], c["supplier"]], "refs": {"contract": c["id"]},
                           "strength": round(min(0.8, 0.5 + 0.1 * (z - 3)), 2), "value_eur": c["value"], "event_date": c["award"],
                           "metrics": {"robust_z": round(float(z), 2), "value": c["value"]},
                           "baseline": {"group": f"CPV {key[0]}* · {key[1]} · {key[2]}", "n": len(cs), "median_value": round(float(2.718281828 ** med))},
                           "evidence_doc_ids": docs(c["doc"]),
                           "summary": f"Costs {c['value'] / 2.718281828 ** med:.1f}× the typical price of {len(cs)} similar contracts"}
