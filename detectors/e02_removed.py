"""E02 (M4): a published decision was deleted or withdrawn. We keep our archived copy."""
from core.models import DecisionChange, PublicDecision
from detectors.base import Detector, fingerprint, register


@register
class E02Removed(Detector):
    id, family, version = "E02", "E", "1.0"
    record_types = {"decision_change"}
    description = "A published decision disappeared or was revoked"
    innocent_reasons = ["Legal revocation published with reasons", "Duplicate upload removed"]

    def run(self, session, ctx):
        for ch, d in session.query(DecisionChange, PublicDecision).join(PublicDecision, PublicDecision.id == DecisionChange.decision_id) \
                .filter(DecisionChange.kind == "removed"):
            yield {"fingerprint": fingerprint(ch.id), "entity_ids": [d.org_id], "refs": {"decision": d.id}, "strength": 0.6,
                   "value_eur": d.amount, "event_date": ch.detected_at.date(), "metrics": {"after": ch.after},
                   "evidence_doc_ids": [ch.before_doc_id] if ch.before_doc_id else [],
                   "summary": f"Decision {d.id.split(':', 1)[1]} was removed or revoked after publication (we kept a copy)"}
