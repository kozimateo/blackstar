"""C09: PhoenixCompany (spec §5, C: Companies)."""
from datetime import timedelta

from core.models import Entity, Relation
from detectors._company import cluster_attrs, d, people_of, supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C09PhoenixCompany(Detector):
    id, family, version = "C09", "C", "1.0"
    record_types = {"contract", "entity", "relation"}
    description = "New company with the same directors after the previous one dissolved with debts"
    innocent_reasons = ["Directors may legitimately start again after an honest failure"]

    def run(self, session, ctx):
        by, ents = supplier_contracts(session)
        for cl, contracts in by.items():
            a = cluster_attrs(session, cl)
            inc = d(a.get("incorporation_date"))
            if not inc:
                continue
            directors = {e.cluster_id for r, e in people_of(session, cl, ("officer_of", "owner_of")) if e.kind == "person"}
            for p in directors:
                for r in session.query(Relation).join(Entity, Entity.id == Relation.src_id) \
                        .filter(Entity.cluster_id == p, Relation.type.in_(("officer_of", "owner_of"))):
                    old = session.get(Entity, r.dst_id)
                    if not old or old.cluster_id == cl:
                        continue
                    oa = cluster_attrs(session, old.cluster_id)
                    diss = d(oa.get("dissolution_date"))
                    bad = oa.get("insolvency_history") or any(k in str(oa.get("status", "")).lower()
                                                               for k in ("liquidat", "insolv", "bankrupt", "πτώχευσ", "εκκαθάρ"))
                    if diss and bad and timedelta(days=-180) <= inc - diss <= timedelta(days=730):
                        yield {"fingerprint": fingerprint(cl, old.cluster_id), "entity_ids": [cl, old.cluster_id, p],
                               "strength": 0.6, "metrics": {"old_company": old.canonical_name, "dissolved": str(diss),
                                                            "new_incorporated": str(inc), "shared_person": p},
                               "value_eur": sum(c.value_eur or 0 for c in contracts), "event_date": inc,
                               "summary": f"{ents[cl].canonical_name} was set up {(inc - diss).days} days after "
                                          f"{old.canonical_name} closed with debts, with the same director"}
                        break
