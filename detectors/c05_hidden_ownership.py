"""C05: HiddenOwnership (spec §5, C: Companies)."""

from detectors._company import OFFSHORE, cluster_attrs, d, owner_chain, people_of, supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C05HiddenOwnership(Detector):
    id, family, version = "C05", "C", "1.0"
    record_types = {"contract", "relation", "entity"}
    description = "Offshore company in the ownership chain, nominee directors, or no owner disclosed where required"
    innocent_reasons = ["Listed groups sometimes hold assets through holding companies in low-tax jurisdictions",
                        "Ownership may be disclosed in a register we don't read yet"]

    def run(self, session, ctx):
        by, ents = supplier_contracts(session)
        for cl, contracts in by.items():
            reasons, strength = [], 0.0
            chain = owner_chain(session, cl)
            off = [(lvl, e) for lvl, e in chain if (e.country or "") in OFFSHORE]
            if off:
                reasons.append(f"owner in {off[0][1].country} ({off[0][1].canonical_name}, level {off[0][0]})")
                strength = max(strength, 0.6 if off[0][0] == 1 else 0.5)
            a = cluster_attrs(session, cl)
            if a.get("psc_statement") in ("psc-exists-but-not-identified", "psc-details-not-confirmed",
                                          "psc-contacted-but-no-response", "none-listed"):
                reasons.append(f"owner not disclosed ({a['psc_statement']})")
                strength = max(strength, 0.5)
            nominees = [e for r, e in people_of(session, cl, ("officer_of",)) if "nominee" in str((r.attrs or {}).get("role", "")).lower()
                        or (e.attrs or {}).get("nominee")]
            if nominees:
                reasons.append(f"nominee director ({nominees[0].canonical_name})")
                strength = max(strength, 0.6)
            if len(reasons) > 1:
                strength = min(0.7, strength + 0.1)
            if reasons:
                top = max(contracts, key=lambda c: c.value_eur or 0)
                yield {"fingerprint": fingerprint(cl), "entity_ids": [cl] + [e.cluster_id for _, e in off[:3]],
                       "strength": strength, "metrics": {"reasons": reasons, "chain": [(l, e.canonical_name, e.country) for l, e in chain[:6]]},
                       "value_eur": sum(c.value_eur or 0 for c in contracts), "event_date": d(top.award_date),
                       "summary": f"{ents[cl].canonical_name}: " + "; ".join(reasons)}
