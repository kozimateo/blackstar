"""E05 (O2): a public body's document was authored or last edited by someone at a private company."""
import re

from core import normalize as N
from core.models import DocMeta, PublicDecision
from detectors.base import Detector, fingerprint, register


@register
class E05DocAuthorCompany(Detector):
    id, family, version = "E05", "E", "1.0"
    record_types = {"doc_meta"}
    description = "File metadata says a private company wrote the public body's document"
    innocent_reasons = ["Consultant hired openly to draft it", "Template reused from a supplier"]

    def run(self, session, ctx):
        for d in session.query(PublicDecision).filter(PublicDecision.fields.isnot(None)):
            did = (d.fields or {}).get("pdf_doc_id")
            if not did:
                continue
            m = session.get(DocMeta, did)
            if not m:
                continue
            who = [x for x in (m.company, m.author, (m.raw or {}).get("last_modified_by")) if x]
            hit = next((w for w in who if N.looks_like_business(w) and not re.search(r"δήμ|υπουργ|περιφ|ministry|municipal", w, re.I)), None)
            if hit:
                yield {"fingerprint": fingerprint(d.id, hit), "entity_ids": [d.org_id], "refs": {"decision": d.id},
                       "strength": 0.4, "event_date": d.issue_date, "metrics": {"metadata": who},
                       "evidence_doc_ids": [did], "summary": f"Document metadata names '{hit}' as author/company"}
