"""M4 Silent Edits: re-fetch published decisions on a schedule and compare with our archived copy.
Recent decisions (< 60 days) are checked daily, older ones weekly. A change keeps both copies (before/after)."""
import json
import logging
from datetime import timedelta

from sqlalchemy import or_

from core.archive import archive_bytes
from core.models import DecisionChange, PublicDecision, now as _now
from ingest import diavgeia

log = logging.getLogger("m4")
WATCHED = ("amount", "suppliers", "issue_date", "subject", "cpv", "doc_hash", "signers")
REVOKED = ("REVOKED", "Ανακληθείσα", "ΑΝΑΚΛΗΘΗΚΕ", "PENDING_REVOCATION")


def due(session, limit=500, now=None):
    now = now or _now()
    recent_cut = (now - timedelta(days=60)).date()
    q = session.query(PublicDecision).filter(PublicDecision.source == "diavgeia", PublicDecision.status != "removed").filter(
        or_(PublicDecision.last_checked.is_(None),
            (PublicDecision.issue_date >= recent_cut) & (PublicDecision.last_checked < now - timedelta(days=1)),
            (PublicDecision.issue_date < recent_cut) & (PublicDecision.last_checked < now - timedelta(days=7))))
    return q.order_by(PublicDecision.last_checked.asc().nullsfirst()).limit(limit).all()


def recheck(session, rows=None, transport=None, now=None):
    now = now or _now()
    out = {"checked": 0, "changed": 0, "removed": 0, "new_version": 0}
    for row in rows if rows is not None else due(session, now=now):
        ada = row.id.split(":", 1)[1]
        try:
            code, live = diavgeia.fetch_decision(ada, transport)
        except Exception as e:  # noqa: BLE001
            log.warning("m4 fetch %s failed: %s", ada, type(e).__name__)
            continue
        out["checked"] += 1
        row.last_checked = now
        if code in (404, 410) or (live and str(live.get("status", "")).upper() in REVOKED):
            if row.status != "removed":
                row.status = "removed"
                session.add(DecisionChange(decision_id=row.id, kind="removed", before=row.fields,
                                           after={"http": code, "status": (live or {}).get("status")}, before_doc_id=row.source_doc_id))
                out["removed"] += 1
            continue
        new = diavgeia.comparable_fields(live)
        changed = {k: (row.fields or {}).get(k) for k in WATCHED if (row.fields or {}).get(k) != new.get(k)}
        if not changed:
            continue
        doc = archive_bytes(session, json.dumps(live, ensure_ascii=False).encode(),
                            url=f"https://diavgeia.gov.gr/luminapi/api/decisions/{ada}", source="diavgeia",
                            content_type="application/json", meta={"ada": ada, "m4": True, "version": live.get("versionId")})
        new_version = live.get("versionId") and live.get("versionId") != row.version_id
        session.add(DecisionChange(decision_id=row.id, kind="new_version" if new_version else "fields_changed",
                                   before={k: (row.fields or {}).get(k) for k in changed}, after={k: new.get(k) for k in changed},
                                   before_doc_id=row.source_doc_id, after_doc_id=doc.id,
                                   amended_by=live.get("versionId") if new_version else None))
        out["new_version" if new_version else "changed"] += 1
        row.status = "changed"
        row.fields, row.version_id, row.source_doc_id = new, live.get("versionId"), doc.id
    session.flush()
    return out
