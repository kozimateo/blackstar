"""C07: TinyCompanyHugeContract (spec §5, C: Companies)."""


from detectors._company import cluster_attrs, d, supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C07TinyCompanyHugeContract(Detector):
    id, family, version = "C07", "C", "1.0"
    record_types = {"contract", "entity"}
    description = "Contract > 5× last year's revenue, or < 3 employees, or no filed accounts"
    innocent_reasons = ["Subcontracting model: a small prime contractor with large subcontractors",
                        "Accounts not yet due for a young company"]

    def run(self, session, ctx):
        by, ents = supplier_contracts(session)
        for cl, contracts in by.items():
            a = cluster_attrs(session, cl)
            for c in contracts:
                v = c.value_eur or 0
                if v < 100_000:
                    continue
                why, s = [], 0.0
                rev = a.get("revenue")
                if rev is not None and float(rev) >= 0 and v > 5 * max(float(rev), 1):
                    why.append(f"contract is {v / max(float(rev), 1):,.0f}× last year's revenue" if rev else "no revenue last year")
                    s = max(s, 0.8 if v > 20 * max(float(rev), 1) else 0.6)
                if a.get("employees") is not None and int(a["employees"]) < 3:
                    why.append(f"{a['employees']} employees")
                    s = max(s, 0.5)
                if a.get("accounts_filed") is False or (a.get("accounts_overdue") is True):
                    why.append("no filed accounts")
                    s = max(s, 0.5)
                if why:
                    yield {"fingerprint": fingerprint(c.id), "entity_ids": [cl], "refs": {"contract": c.id}, "strength": s,
                           "metrics": {"value_eur": v, "revenue": rev, "employees": a.get("employees"), "why": why},
                           "value_eur": v, "event_date": d(c.award_date),
                           "summary": f"Tiny company, big contract: {ents[cl].canonical_name} ({'; '.join(why)})"}
