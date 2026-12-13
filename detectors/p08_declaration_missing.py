"""P08: required declaration not filed, or filed late (for officials whose office requires one, in countries where
we hold the declarations register: DECLARATION_COUNTRIES, default GR)."""
from datetime import date

from core import config
from core.models import Declaration, Entity
from detectors._frame import frame
from detectors._people import positions
from detectors.base import Detector, fingerprint, register

REQUIRES = ("μέλος της Βουλής", "Υπουργ", "Υφυπουργ", "Δήμαρχ", "Περιφερειάρχ", "Member of Parliament", "Minister", "mayor")


@register
class P08DeclarationMissing(Detector):
    id, family, version = "P08", "P", "1.0"
    record_types = {"declaration", "position"}
    description = "Asset declaration missing or filed late"
    innocent_reasons = ["Filed but not yet published", "Extension granted"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        countries = set((config.get("DECLARATION_COUNTRIES") or "GR").split(","))
        have = {}
        for d in session.query(Declaration):
            have[(cl.get(d.person_id), d.year)] = d
        years_covered = {y for (_, y) in have}
        if not years_covered:
            return  # no register loaded yet: we can't say anything is missing
        for person, poss in positions(session, cl).items():
            e = session.query(Entity).filter_by(cluster_id=person).first()
            if not e or e.country not in countries:
                continue
            for y in sorted(years_covered):
                held = [p for p in poss if any(k.lower() in (p.role or "").lower() for k in REQUIRES)
                        and (p.start is None or p.start <= date(y, 12, 31)) and (p.end is None or p.end >= date(y, 1, 1))]
                if not held:
                    continue
                d = have.get((person, y))
                if d is None:
                    yield {"fingerprint": fingerprint(person, y, "missing"), "entity_ids": [person], "strength": 0.3,
                           "metrics": {"year": y, "role": held[0].role}, "summary": f"No asset declaration found for {y} ({held[0].role})"}
                elif d.due_date and d.filed_date and d.filed_date > d.due_date:
                    yield {"fingerprint": fingerprint(person, y, "late"), "entity_ids": [person], "strength": 0.3,
                           "metrics": {"year": y, "filed": str(d.filed_date), "due": str(d.due_date)},
                           "evidence_doc_ids": [d.source_doc_id] if d.source_doc_id else [],
                           "summary": f"{y} declaration filed {(d.filed_date - d.due_date).days} days late"}
