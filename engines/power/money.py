"""M10 Money Moves: disclosed trades (as filed, owner included), the public events near them, and P03 flags."""
from datetime import timedelta

from core.models import Flag, PublicEvent, SourceDocument, Trade


def money_moves(session, person_entity_ids, cluster_id, window=30):
    trades = session.query(Trade).filter(Trade.person_id.in_(person_entity_ids)).order_by(Trade.date.desc()).limit(500).all()
    flagged = {}
    for f in session.query(Flag).filter(Flag.detector_id == "P03"):
        if cluster_id in (f.entity_ids or []):
            flagged.setdefault((f.refs or {}).get("trade"), []).append(f)
    events = {}
    if trades:
        lo, hi = min(t.date for t in trades if t.date), max(t.date for t in trades if t.date)
        for e in session.query(PublicEvent).filter(PublicEvent.date >= lo, PublicEvent.date <= hi + timedelta(days=window)):
            events.setdefault(e.sector, []).append(e)
    docs = {d.id: d.url for d in session.query(SourceDocument).filter(SourceDocument.id.in_({t.source_doc_id for t in trades if t.source_doc_id}))} if trades else {}
    rows = []
    for t in trades:
        near = [e for e in events.get(t.sector, []) if t.date and timedelta(0) <= e.date - t.date <= timedelta(days=window)]
        rows.append({"date": str(t.date), "filed": str(t.filed_date) if t.filed_date else None,
                     "late_days": (t.filed_date - t.date).days - 45 if t.filed_date and t.date and (t.filed_date - t.date).days > 45 else 0,
                     "owner": t.owner, "ticker": t.ticker, "asset": t.asset, "kind": t.kind, "amount": [t.amount_min, t.amount_max],
                     "sector": t.sector, "events_after": [{"date": str(e.date), "title": e.title} for e in near[:3]],
                     "flag": [f.summary for f in flagged.get(t.id, [])][:1], "source": docs.get(t.source_doc_id)})
    return rows
