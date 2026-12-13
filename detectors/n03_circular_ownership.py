"""N03: circular ownership (cycles in owner_of)."""
from core.graph import ownership_cycles
from detectors.base import Detector, fingerprint, register


@register
class N03CircularOwnership(Detector):
    id, family, version = "N03", "N", "1.0"
    record_types = {"relation"}
    description = "Companies that own each other in a circle, hiding who is really in control"
    innocent_reasons = ["Cross-shareholdings inside a listed group"]

    def run(self, session, ctx):
        for cyc in ownership_cycles(session):
            yield {"fingerprint": fingerprint(sorted(cyc)), "entity_ids": list(cyc), "strength": 0.5,
                   "metrics": {"cycle_length": len(cyc)}, "summary": f"Circular ownership through {len(cyc)} companies"}
