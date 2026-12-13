"""P09: a campaign donor (company, or through its employees/officers as filed) later wins contracts from the
recipient politician's body."""
from collections import defaultdict
from datetime import timedelta

from core.models import Donation
from detectors._frame import frame
from detectors._people import positions
from detectors.base import Detector, fingerprint, register


@register
class P09DonorThenContract(Detector):
    id, family, version = "P09", "P", "1.0"
    record_types = {"donation", "contract", "position"}
    description = "Donor company later wins contracts from the politician's body"
    innocent_reasons = ["Large companies donate widely; check whether the award was competitive"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cl = F["cluster"]
        wins = defaultdict(list)
        for c in F["contracts"]:
            if c["supplier"] is not None and c["award"]:
                wins[(c["supplier"], c["buyer"])].append(c)
        pos = positions(session, cl)
        agg = defaultdict(lambda: {"amount": 0.0, "first": None, "ids": []})
        for d in session.query(Donation):
            donor = cl.get(d.donor_id) if d.donor_id else cl.get(d.employer_id)
            if donor is None or not d.recipient_id:
                continue
            k = (donor, cl.get(d.recipient_id))
            agg[k]["amount"] += d.amount or 0
            agg[k]["first"] = min(filter(None, [agg[k]["first"], d.date])) if d.date else agg[k]["first"]
            agg[k]["ids"].append(d.id)
        for (donor, pol), a in agg.items():
            for p in pos.get(pol, []):
                hits = [c for c in wins.get((donor, cl.get(p.body_id)), []) if a["first"] and timedelta(0) <= c["award"] - a["first"] <= timedelta(days=4 * 365)]
                if hits:
                    yield {"fingerprint": fingerprint(donor, pol, p.body_id), "entity_ids": [donor, pol, cl.get(p.body_id)],
                           "refs": {"donations": a["ids"][:50], "contracts": [c["id"] for c in hits]}, "strength": 0.5,
                           "value_eur": sum(c["value"] or 0 for c in hits), "event_date": max(c["award"] for c in hits),
                           "metrics": {"donated": round(a["amount"], 2), "first_donation": str(a["first"]), "contracts": len(hits)},
                           "summary": f"Donor (≈{a['amount']:,.0f} in donations) later won {len(hits)} contract(s) from the {p.role}'s body"}
