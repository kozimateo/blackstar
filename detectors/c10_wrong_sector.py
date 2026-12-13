"""C10: WrongSector (spec §5, C: Companies)."""

from detectors._company import CPV_NACE, GOODS, cluster_attrs, d, nace_divisions, supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C10WrongSector(Detector):
    id, family, version = "C10", "C", "1.0"
    record_types = {"contract", "entity"}
    description = "Registered activity code doesn't match the contract's CPV code"
    innocent_reasons = ["Activity codes are often out of date", "Company may act as a general contractor"]

    def run(self, session, ctx):
        by, ents = supplier_contracts(session)
        for cl, contracts in by.items():
            divs = nace_divisions(cluster_attrs(session, cl).get("activity_codes"))
            if not divs:
                continue
            for c in contracts:
                cpv = (c.cpv or "")[:2]
                ok = CPV_NACE.get(cpv)
                if not ok:
                    continue
                if divs & ok or (cpv in GOODS and divs & {"46", "47"}) or divs & {"64", "70"}:
                    continue
                yield {"fingerprint": fingerprint(c.id), "entity_ids": [cl], "refs": {"contract": c.id}, "strength": 0.3,
                       "metrics": {"cpv": c.cpv, "activity_divisions": sorted(divs), "expected": sorted(ok)},
                       "value_eur": c.value_eur, "event_date": d(c.award_date),
                       "summary": f"{ents[cl].canonical_name} (activity {', '.join(sorted(divs))}) won a CPV {c.cpv} contract"}
