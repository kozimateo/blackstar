"""C02: WebsiteNewerThanTender (spec §5, C: Companies)."""

from core.models import Tender
from detectors._company import cluster_attrs, d, supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C02WebsiteNewerThanTender(Detector):
    id, family, version = "C02", "C", "1.0"
    record_types = {"contract", "entity"}
    description = "Website registered after the tender was published, or no website for a large contract"
    innocent_reasons = ["Small local firms often have no website", "Company moved to a new domain"]
    LARGE = 1_000_000

    def run(self, session, ctx):
        by, ents = supplier_contracts(session)
        for cl, contracts in by.items():
            a = cluster_attrs(session, cl)
            web_reg = d(a.get("website_registered"))
            for c in contracts:
                t = session.get(Tender, c.tender_id) if c.tender_id else None
                pub = d(t.publish_date) if t else None
                if web_reg and pub and web_reg > pub:
                    yield {"fingerprint": fingerprint(c.id, "late"), "entity_ids": [cl], "refs": {"contract": c.id},
                           "strength": 0.5, "metrics": {"website_registered": str(web_reg), "tender_published": str(pub),
                                                        "website": a.get("website")},
                           "value_eur": c.value_eur, "event_date": pub,
                           "summary": f"{ents[cl].canonical_name}'s website was registered after the tender was published"}
                elif not a.get("website") and a.get("website_checked") and (c.value_eur or 0) >= self.LARGE:
                    yield {"fingerprint": fingerprint(c.id, "none"), "entity_ids": [cl], "refs": {"contract": c.id},
                           "strength": 0.3, "metrics": {"website": None, "value_eur": c.value_eur},
                           "value_eur": c.value_eur, "event_date": d(c.award_date),
                           "summary": f"{ents[cl].canonical_name} has no website but won a contract worth €{c.value_eur:,.0f}"}
