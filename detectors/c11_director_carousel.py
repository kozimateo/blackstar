"""C11: DirectorCarousel (spec §5, C: Companies)."""
from collections import defaultdict

from core.models import Entity, Relation
from detectors._company import people_of, supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C11DirectorCarousel(Detector):
    id, family, version = "C11", "C", "1.0"
    record_types = {"relation", "entity", "contract"}
    description = "A director of more than 10 companies, or of companies incorporated on the same day"
    innocent_reasons = ["Professional directors of group subsidiaries", "Company-formation agents"]

    def run(self, session, ctx):
        by, ents = supplier_contracts(session)
        for cl in by:
            for r, person in people_of(session, cl, ("officer_of",)):
                if person.kind != "person":
                    continue
                pids = [x.id for x in session.query(Entity.id).filter_by(cluster_id=person.cluster_id)]
                comps = {e.cluster_id: e for e in session.query(Entity).join(Relation, Relation.dst_id == Entity.id)
                         .filter(Relation.src_id.in_(pids), Relation.type == "officer_of")}
                n = len(comps)
                days = defaultdict(int)
                for e in comps.values():
                    inc = (e.attrs or {}).get("incorporation_date")
                    if inc:
                        days[inc] += 1
                same_day = max(days.values(), default=0)
                if n > 10 or same_day >= 3:
                    yield {"fingerprint": fingerprint(cl, person.cluster_id), "entity_ids": [cl, person.cluster_id],
                           "strength": 0.4, "metrics": {"companies": n, "max_same_day_incorporations": same_day},
                           "baseline": {"threshold_companies": 10, "same_day": 3},
                           "summary": f"{ents[cl].canonical_name}'s director {person.canonical_name} runs {n} companies"
                                      + (f", {same_day} set up on the same day" if same_day >= 3 else "")}
