"""C06: SanctionsPep (spec §5, C: Companies)."""

from core.models import Entity, SanctionEntry, SanctionMatch
from detectors._company import people_of, supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C06SanctionsPep(Detector):
    id, family, version = "C06", "C", "1.0"
    record_types = {"entity", "relation"}
    description = "OpenSanctions hit (sanctions, PEP, crime) on the company, an owner or a director (≥2 attributes)"
    innocent_reasons = ["Same name and country but a different person or company: check the identifiers",
                        "PEP status is not wrongdoing; it means extra scrutiny"]

    def run(self, session, ctx):
        by, ents = supplier_contracts(session)
        for cl in by:
            members = [e.id for e in session.query(Entity.id).filter_by(cluster_id=cl)]
            linked = [(None, e) for e in session.query(Entity).filter(Entity.id.in_(members))]
            linked += [(r.type, e) for r, e in people_of(session, cl)]
            for role, e in linked:
                for m in session.query(SanctionMatch).filter(SanctionMatch.entity_id == e.id, SanctionMatch.status != "rejected"):
                    se = session.get(SanctionEntry, m.entry_id)
                    topics = set(m.topics or [])
                    base = 0.9 if "sanction" in topics else 0.7 if "crime" in topics or "debarment" in topics else 0.5
                    strength = round(base * (1.0 if "identifier" in (m.basis or []) or m.status == "confirmed" else 0.85), 2)
                    who = "the company" if role is None else ("an owner" if role == "owner_of" else "a director")
                    yield {"fingerprint": fingerprint(cl, e.id, m.entry_id), "entity_ids": [cl, e.cluster_id],
                           "strength": strength, "metrics": {"entry": m.entry_id, "topics": sorted(topics), "basis": m.basis,
                                                             "list_name": se.name if se else None, "who": who},
                           "summary": f"{ents[cl].canonical_name}: {who} ({e.canonical_name}) matches "
                                      f"{'a sanctions list' if 'sanction' in topics else 'a PEP/crime list'} entry"}
