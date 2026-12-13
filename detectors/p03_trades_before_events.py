"""P03 (M10): disclosed trades within 30 days before a hearing, vote or announcement in that sector.
(The abnormal 30-day return is added when a price source is configured.)"""
from datetime import timedelta

from core.models import PublicEvent, Trade
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class P03TradesBeforeEvents(Detector):
    id, family, version = "P03", "P", "1.0"
    record_types = {"trade", "public_event"}
    description = "Official (or spouse, as filed) traded shares in a sector shortly before a related hearing or vote"
    innocent_reasons = ["Trade made by an independent adviser (blind trust not declared)", "Routine rebalancing"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        events = [e for e in session.query(PublicEvent) if e.date and e.sector]
        for t in session.query(Trade):
            if not t.date or not t.sector:
                continue
            for e in events:
                if e.sector == t.sector and timedelta(0) <= e.date - t.date <= timedelta(days=30):
                    member = not e.person_ids or t.person_id in (e.person_ids or [])
                    yield {"fingerprint": fingerprint(t.id, e.id), "entity_ids": [cl.get(t.person_id)], "refs": {"trade": t.id, "event": e.id},
                           "strength": 0.6 if member and e.person_ids else 0.4, "value_eur": t.amount_max, "event_date": t.date,
                           "metrics": {"ticker": t.ticker, "kind": t.kind, "owner": t.owner, "days_before": (e.date - t.date).days,
                                       "event": e.title, "amount": [t.amount_min, t.amount_max]},
                           "evidence_doc_ids": [x for x in (t.source_doc_id, e.source_doc_id) if x],
                           "summary": f"{t.kind} of {t.ticker} ({t.owner}) {(e.date - t.date).days} days before: {e.title[:120]}"}
