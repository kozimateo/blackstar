"""P04: joins a company's board/staff within 2 years of leaving an office that awarded it contracts."""
from datetime import timedelta

from core.models import Entity, Relation
from detectors._frame import frame
from detectors._people import positions
from detectors.base import Detector, fingerprint, register


@register
class P04RevolvingDoor(Detector):
    id, family, version = "P04", "P", "1.0"
    record_types = {"position", "relation", "contract"}
    description = "Former official joins a company their old office paid"
    innocent_reasons = ["Cooling-off period respected and approved by an ethics body"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cl = F["cluster"]
        paid = {(c["buyer"], c["supplier"]) for c in F["contracts"] if c["buyer"] is not None and c["supplier"] is not None}
        for person, poss in positions(session, cl).items():
            ids = [e.id for e in session.query(Entity.id).filter_by(cluster_id=person)]
            jobs = session.query(Relation).filter(Relation.src_id.in_(ids), Relation.type == "officer_of", Relation.start.isnot(None)).all()
            for pos in poss:
                if not pos.end:
                    continue
                for j in jobs:
                    comp = cl.get(j.dst_id)
                    gap = j.start - pos.end
                    if timedelta(0) <= gap <= timedelta(days=730) and (cl.get(pos.body_id), comp) in paid:
                        yield {"fingerprint": fingerprint(person, comp, pos.id), "entity_ids": [person, comp, cl.get(pos.body_id)],
                               "strength": 0.7 if gap.days < 365 else 0.5, "event_date": j.start,
                               "metrics": {"left_office": str(pos.end), "joined": str(j.start), "role": pos.role, "months": gap.days // 30},
                               "evidence_doc_ids": [x for x in (pos.source_doc_id, j.source_doc_id) if x],
                               "summary": f"Joined a company {gap.days // 30} months after leaving the post of {pos.role}, whose office paid it"}
