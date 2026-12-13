"""P06: meeting with company X (or its lobbyist), then within 90 days an award/licence/regulation favouring X."""
import re
from datetime import timedelta

from core.models import LobbyMeeting, PublicEvent
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class P06LobbyingThenFavour(Detector):
    id, family, version = "P06", "P", "1.0"
    record_types = {"lobby_meeting", "contract", "public_event"}
    description = "A company met officials and soon after got a contract or favourable decision"
    innocent_reasons = ["Meetings are normal consultation", "The award followed an open tender started earlier"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cl = F["cluster"]
        awards = {}
        for c in F["contracts"]:
            if c["supplier"] is not None and c["award"]:
                awards.setdefault(c["supplier"], []).append(c)
        favours = [e for e in session.query(PublicEvent) if e.org_ids and e.date]
        for m in session.query(LobbyMeeting):
            if not m.date or not m.org_id:
                continue
            org = cl.get(m.org_id)
            body = None
            mb = re.search(r"body:(\d+)", m.topic or "")
            if mb:
                body = cl.get(int(mb.group(1)))
            hits = [c for c in awards.get(org, []) if timedelta(0) <= c["award"] - m.date <= timedelta(days=90)
                    and (body is None or c["buyer"] == body)]
            fav = [e for e in favours if org in [cl.get(x) for x in e.org_ids] and timedelta(0) <= e.date - m.date <= timedelta(days=90)]
            if hits or fav:
                s = 0.7 if hits and body is not None else 0.55 if hits else 0.4
                yield {"fingerprint": fingerprint(m.id), "entity_ids": [org] + ([cl.get(m.person_id)] if m.person_id else []) + ([body] if body else []),
                       "refs": {"meeting": m.id, "contracts": [c["id"] for c in hits], "events": [e.id for e in fav]}, "strength": s,
                       "value_eur": sum(c["value"] or 0 for c in hits), "event_date": m.date,
                       "metrics": {"meeting": str(m.date), "awards": len(hits), "favourable_decisions": len(fav)},
                       "evidence_doc_ids": [x for x in (m.source_doc_id,) if x],
                       "summary": f"Lobby contact on {m.date}, then {len(hits)} award(s){' and a favourable decision' if fav else ''} within 90 days"}
