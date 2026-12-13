"""C08: DormantRevival (spec §5, C: Companies)."""

from detectors._company import cluster_attrs, d, supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C08DormantRevival(Detector):
    id, family, version = "C08", "C", "1.0"
    record_types = {"contract", "entity"}
    description = "No filings or activity for 2+ years, then large awards"
    innocent_reasons = ["Filing data incomplete in the registry", "Company reactivated after a legitimate pause"]
    LARGE = 250_000

    def run(self, session, ctx):
        by, ents = supplier_contracts(session)
        for cl, contracts in by.items():
            a = cluster_attrs(session, cl)
            last = d(a.get("last_filing_date")) or d(a.get("last_accounts"))
            dormant = str(a.get("status") or "").lower() == "dormant" or a.get("accounts_type") == "dormant"
            for c in contracts:
                aw = d(c.award_date)
                if not aw or (c.value_eur or 0) < self.LARGE:
                    continue
                gap = (aw - last).days if last else None
                if dormant or (gap is not None and gap > 730):
                    yield {"fingerprint": fingerprint(c.id), "entity_ids": [cl], "refs": {"contract": c.id}, "strength": 0.5,
                           "metrics": {"last_filing": str(last) if last else None, "gap_days": gap, "dormant_flag": dormant},
                           "value_eur": c.value_eur, "event_date": aw,
                           "summary": f"{ents[cl].canonical_name} was inactive {gap // 365 if gap else '?'}+ years before winning €{c.value_eur:,.0f}"}
