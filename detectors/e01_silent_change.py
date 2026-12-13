"""E01 (M4): amount, supplier or date changed without a new amending decision."""
from core.models import DecisionChange, PublicDecision
from detectors.base import Detector, fingerprint, register

KEY = ("amount", "suppliers", "issue_date")


@register
class E01SilentChange(Detector):
    id, family, version = "E01", "E", "1.0"
    record_types = {"decision_change"}
    description = "A published decision's amount, supplier or date changed after publication"
    innocent_reasons = ["Official correction ('ορθή επανάληψη') published as a new version", "Typo fixed by the publisher"]

    def run(self, session, ctx):
        for ch, d in session.query(DecisionChange, PublicDecision).join(PublicDecision, PublicDecision.id == DecisionChange.decision_id) \
                .filter(DecisionChange.kind.in_(("fields_changed", "new_version"))):
            keys = [k for k in KEY if k in (ch.before or {})]
            if not keys:
                continue
            silent = ch.kind == "fields_changed"
            yield {"fingerprint": fingerprint(ch.id), "entity_ids": [d.org_id], "refs": {"decision": d.id, "change": ch.id},
                   "strength": 0.9 if silent else 0.4, "value_eur": d.amount, "event_date": ch.detected_at.date(),
                   "metrics": {"changed": keys, "before": {k: ch.before.get(k) for k in keys}, "after": {k: (ch.after or {}).get(k) for k in keys},
                               "official_new_version": not silent},
                   "evidence_doc_ids": [x for x in (ch.before_doc_id, ch.after_doc_id) if x],
                   "summary": ("Silently changed after publication: " if silent else "Changed by a new version: ") + ", ".join(keys)}
