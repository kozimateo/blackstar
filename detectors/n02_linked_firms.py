"""N02: linked-firm clusters: companies joined by shared officers/owners that win from the same buyer."""
from collections import defaultdict

from core.models import Entity, Relation
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class N02LinkedFirms(Detector):
    id, family, version = "N02", "N", "1.0"
    record_types = {"relation", "contract"}
    description = "Companies with the same people behind them win from the same buyer"
    innocent_reasons = ["Group companies with disclosed common ownership"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cl = F["cluster"]
        people = defaultdict(set)  # person cluster -> company clusters
        for r in session.query(Relation).filter(Relation.type.in_(("officer_of", "owner_of"))):
            people[cl.get(r.src_id)].add(cl.get(r.dst_id))
        kinds = dict(session.query(Entity.cluster_id, Entity.kind).all())
        wins = defaultdict(lambda: defaultdict(float))  # buyer -> supplier -> value
        for c in F["contracts"]:
            if c["buyer"] is not None and c["supplier"] is not None:
                wins[c["buyer"]][c["supplier"]] += c["value"] or 0
        seen = set()
        for person, comps in people.items():
            if kinds.get(person) not in ("person", "company") or len(comps) < 2:
                continue
            for buyer, sups in wins.items():
                linked = sorted(comps & set(sups))
                if len(linked) >= 2:
                    key = (buyer, tuple(linked))
                    if key in seen:
                        continue
                    seen.add(key)
                    yield {"fingerprint": fingerprint(buyer, linked), "entity_ids": linked + [buyer, person], "strength": 0.6,
                           "value_eur": sum(sups[s] for s in linked),
                           "metrics": {"companies": linked, "shared_person": person, "buyer": buyer},
                           "summary": f"{len(linked)} companies sharing a director/owner all win contracts from the same buyer"}
