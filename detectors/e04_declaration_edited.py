"""E04 (M4): an asset/interest declaration changed after filing (declarations are watched from Phase 4)."""
from core.models import DecisionChange, PublicDecision
from detectors.base import Detector, fingerprint, register


@register
class E04DeclarationEdited(Detector):
    id, family, version = "E04", "E", "1.0"
    record_types = {"decision_change"}
    description = "An official's asset or interest declaration was edited after it was filed"
    innocent_reasons = ["Late correction submitted through the official process"]

    def run(self, session, ctx):
        for ch, d in session.query(DecisionChange, PublicDecision).join(PublicDecision, PublicDecision.id == DecisionChange.decision_id) \
                .filter(PublicDecision.dtype == "declaration", DecisionChange.kind != "removed"):
            yield {"fingerprint": fingerprint(ch.id), "entity_ids": [d.org_id], "refs": {"decision": d.id}, "strength": 0.7,
                   "event_date": ch.detected_at.date(), "metrics": {"before": ch.before, "after": ch.after},
                   "evidence_doc_ids": [x for x in (ch.before_doc_id, ch.after_doc_id) if x],
                   "summary": "Declaration changed after filing: " + ", ".join(sorted((ch.before or {}).keys()))}
