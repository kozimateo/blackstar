"""C04: MassAddress (spec §5, C: Companies)."""
from collections import defaultdict

from core import normalize as N
from core.models import Entity
from detectors._company import supplier_contracts
from detectors.base import Detector, fingerprint, register


@register
class C04MassAddress(Detector):
    id, family, version = "C04", "C", "1.0"
    record_types = {"entity"}
    description = "More than 20 companies registered at the same address (virtual office)"
    innocent_reasons = ["Registered-agent or accountant addresses legally host many companies",
                        "Business centres and incubators"]
    MIN = 20

    def run(self, session, ctx):
        by_addr = defaultdict(set)
        names = {}
        for e in session.query(Entity).filter(Entity.kind == "company"):
            a = (e.attrs or {}).get("registered_address") or (e.attrs or {}).get("address")
            if a:
                key = N.address_norm(a)
                if len(key) >= 8:
                    by_addr[key].add(e.cluster_id)
                    names[key] = a
        suppliers, _ = supplier_contracts(session)
        for key, cls in by_addr.items():
            if len(cls) <= self.MIN:
                continue
            winners = sorted(c for c in cls if c in suppliers)
            for cl in winners or [None]:
                ids = [cl] if cl else sorted(cls)[:20]
                yield {"fingerprint": fingerprint(key, cl), "entity_ids": ids, "strength": 0.3,
                       "metrics": {"companies_at_address": len(cls), "address": names[key]},
                       "baseline": {"threshold": self.MIN},
                       "summary": f"{len(cls)} companies are registered at {names[key]}"}
