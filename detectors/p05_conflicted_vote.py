"""P05: voted on a bill in a sector where they declared an interest."""
from core.models import Bill, Declaration, Vote
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class P05ConflictedVote(Detector):
    id, family, version = "P05", "P", "1.0"
    record_types = {"vote", "declaration"}
    description = "Voted on a law affecting a sector they have a declared stake in"
    innocent_reasons = ["Interest is small or general (e.g. a pension fund)", "Parliament rules allowed the vote after declaring"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        sectors = {}
        for d in session.query(Declaration):
            for s in (d.interests or {}).get("sectors") or []:
                sectors.setdefault(cl.get(d.person_id), set()).add(s)
        for v, b in session.query(Vote, Bill).join(Bill, Bill.id == Vote.bill_id):
            p = cl.get(v.person_id)
            if b.sector and b.sector in sectors.get(p, ()) and v.value in ("FOR", "AGAINST", "yes", "no"):
                yield {"fingerprint": fingerprint(v.id), "entity_ids": [p], "refs": {"vote": v.id, "bill": b.id}, "strength": 0.5,
                       "event_date": v.date, "metrics": {"sector": b.sector, "vote": v.value, "bill": b.title},
                       "evidence_doc_ids": [x for x in (b.source_doc_id,) if x],
                       "summary": f"Voted {v.value} on '{(b.title or '')[:100]}' ({b.sector}) despite a declared interest in that sector"}
