"""E03 (M4/O2): backdated: issue date long before first publication, and the file itself was created later."""
from datetime import timedelta

from core.models import DocMeta, PublicDecision
from detectors.base import Detector, fingerprint, register


@register
class E03Backdated(Detector):
    id, family, version = "E03", "E", "1.0"
    record_types = {"public_decision", "doc_meta"}
    description = "A document carries a date earlier than when it was actually made"
    innocent_reasons = ["Late upload of a genuinely older decision", "Scanned copy of an older signed paper"]

    def run(self, session, ctx):
        for d in session.query(PublicDecision).filter(PublicDecision.issue_date.isnot(None), PublicDecision.published_at.isnot(None)):
            late = (d.published_at.date() - d.issue_date).days
            if late < 30:
                continue
            meta = session.get(DocMeta, (d.fields or {}).get("pdf_doc_id")) if (d.fields or {}).get("pdf_doc_id") else None
            made_after = meta and meta.created and meta.created.date() > d.issue_date + timedelta(days=7)
            if made_after or late >= 180:
                yield {"fingerprint": fingerprint(d.id), "entity_ids": [d.org_id], "refs": {"decision": d.id},
                       "strength": 0.7 if made_after else 0.3, "value_eur": d.amount, "event_date": d.issue_date,
                       "metrics": {"issue_date": str(d.issue_date), "published": str(d.published_at.date()), "days_late": late,
                                   "file_created": str(meta.created) if meta and meta.created else None},
                       "evidence_doc_ids": [x for x in (d.source_doc_id, meta.doc_id if meta else None) if x],
                       "summary": (f"Dated {d.issue_date} but the file was created {meta.created.date()}" if made_after
                                   else f"Published {late} days after its own date")}
