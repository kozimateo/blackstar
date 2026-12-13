"""P02: declared assets grow faster than declared income + 5% return + declared inheritance/gifts."""
from collections import defaultdict

from core.models import Declaration
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class P02AssetsVsIncome(Detector):
    id, family, version = "P02", "P", "1.0"
    record_types = {"declaration"}
    description = "Wealth grew more than declared income can explain"
    innocent_reasons = ["Property revaluation", "Inheritance or gift declared elsewhere", "Spouse's income counted"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        by = defaultdict(list)
        for d in session.query(Declaration):
            if d.year and d.assets is not None:
                by[cl.get(d.person_id)].append(d)
        for person, ds in by.items():
            ds.sort(key=lambda d: d.year)
            for a, b in zip(ds, ds[1:]):
                if b.year != a.year + 1:
                    continue
                extra = float((b.interests or {}).get("inheritance_or_gifts") or 0)
                allowed = (b.income or 0) + 0.05 * (a.assets or 0) + extra
                gap = (b.assets - a.assets) - allowed
                if gap > 20000 and gap > 0.1 * max(a.assets, 1):
                    s = 0.8 if gap > 3 * max(allowed, 1) else 0.65 if gap > allowed else 0.5
                    yield {"fingerprint": fingerprint(person, b.year), "entity_ids": [person], "refs": {"declarations": [a.id, b.id]},
                           "strength": s, "value_eur": gap, "event_date": b.filed_date,
                           "metrics": {"year": b.year, "assets_before": a.assets, "assets_after": b.assets, "income": b.income,
                                       "explained": round(allowed, 2), "gap_eur": round(gap, 2)},
                           "evidence_doc_ids": [x for x in (a.source_doc_id, b.source_doc_id) if x],
                           "summary": f"Declared wealth rose €{b.assets - a.assets:,.0f} in {b.year}; income and a 5% return "
                                      f"explain €{allowed:,.0f} (gap €{gap:,.0f})"}
