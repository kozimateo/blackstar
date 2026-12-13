"""P01: a firm linked to an official (officer, owner, or through a declared relative) wins from a body the official
holds or held power over, within ±2 years."""
from collections import defaultdict

from detectors._frame import docs, frame
from detectors._people import in_window, linked_companies, positions
from detectors.base import Detector, fingerprint, register


@register
class P01LinkedFirmWins(Detector):
    id, family, version = "P01", "P", "1.0"
    record_types = {"position", "relation", "contract"}
    description = "Company linked to an official wins contracts from the body they run or ran"
    innocent_reasons = ["The official may have declared the conflict and recused", "Link may have ended before the award"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cl = F["cluster"]
        wins = defaultdict(list)
        for c in F["contracts"]:
            if c["supplier"] is not None and c["buyer"] is not None:
                wins[(c["supplier"], c["buyer"])].append(c)
        for person, poss in positions(session, cl).items():
            links = linked_companies(session, cl, person)
            if not links:
                continue
            for pos in poss:
                body = cl.get(pos.body_id)
                for comp, typ, via in links:
                    hits = [c for c in wins.get((comp, body), []) if in_window(c["award"], pos.start, pos.end)]
                    if hits:
                        yield {"fingerprint": fingerprint(person, comp, body), "entity_ids": [person, comp, body] + ([via] if via else []),
                               "refs": {"contracts": [c["id"] for c in hits]}, "strength": 0.8,
                               "value_eur": sum(c["value"] or 0 for c in hits), "event_date": max(c["award"] for c in hits),
                               "metrics": {"role": pos.role, "link": typ, "through_declared_relative": bool(via), "contracts": len(hits)},
                               "evidence_doc_ids": docs(pos.source_doc_id, *[c["doc"] for c in hits[:5]]),
                               "summary": f"A company {'linked through a declared relative of' if via else 'run or owned by'} the "
                                          f"{pos.role} won {len(hits)} contract(s) from that body"}
