"""P07: an officially declared relative is contracted (as a sole trader or through their firm) by a body the official controls."""
from collections import defaultdict

from core.models import Relation
from detectors._frame import frame
from detectors._people import in_window, positions
from detectors.base import Detector, fingerprint, register


@register
class P07DeclaredRelativePaid(Detector):
    id, family, version = "P07", "P", "1.0"
    record_types = {"relation", "contract", "position"}
    description = "A declared relative of an official is paid by the body the official runs"
    innocent_reasons = ["Relative hired through an open competition before the official took office"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cl = F["cluster"]
        paid = defaultdict(list)
        for c in F["contracts"]:
            if c["supplier"] is not None:
                paid[(c["supplier"], c["buyer"])].append(c)
        pos = positions(session, cl)
        for r in session.query(Relation).filter(Relation.type == "declared_relative_of"):
            rel, official = cl.get(r.src_id), cl.get(r.dst_id)
            for p in pos.get(official, []):
                hits = [c for c in paid.get((rel, cl.get(p.body_id)), []) if in_window(c["award"], p.start, p.end, years=0)]
                if hits:
                    yield {"fingerprint": fingerprint(rel, official, p.body_id), "entity_ids": [official, rel, cl.get(p.body_id)],
                           "refs": {"contracts": [c["id"] for c in hits]}, "strength": 0.6, "value_eur": sum(c["value"] or 0 for c in hits),
                           "event_date": max(c["award"] for c in hits), "metrics": {"role": p.role, "relation": (r.attrs or {}).get("relation")},
                           "evidence_doc_ids": [x for x in (r.source_doc_id, p.source_doc_id) if x],
                           "summary": f"A declared relative of the {p.role} was paid by that body ({len(hits)} contract(s))"}
