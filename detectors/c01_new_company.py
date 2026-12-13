"""C01: NewCompany (spec §5, C: Companies)."""

from detectors._company import cluster_attrs, d, supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C01NewCompany(Detector):
    id, family, version = "C01", "C", "1.0"
    record_types = {"contract", "entity"}
    description = "Company incorporated less than a year before the award"
    innocent_reasons = ["Special-purpose company set up for a consortium or concession",
                        "Re-registration of an older business under a new legal form"]

    def run(self, session, ctx):
        by, ents = supplier_contracts(session)
        for cl, contracts in by.items():
            inc = d(cluster_attrs(session, cl).get("incorporation_date"))
            if not inc:
                continue
            for c in contracts:
                aw = d(c.award_date) or d(c.sign_date)
                if not aw:
                    continue
                age = (aw - inc).days
                if 0 <= age < 365:
                    yield {"fingerprint": fingerprint(c.id), "entity_ids": [cl], "refs": {"contract": c.id},
                           "strength": 0.7 if age < 90 else 0.4, "metrics": {"age_days_at_award": age, "incorporated": str(inc)},
                           "baseline": {"threshold_days": 365, "strong_below": 90}, "value_eur": c.value_eur,
                           "event_date": aw, "summary": f"{ents[cl].canonical_name} was {age} days old when it won this contract"}
