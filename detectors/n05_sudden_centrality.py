"""N05: sudden centrality: a supplier's number of distinct buyers jumps quarter-on-quarter."""
from collections import defaultdict

from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class N05SuddenCentrality(Detector):
    id, family, version = "N05", "N", "1.0"
    record_types = {"contract"}
    description = "A company suddenly starts winning from many different buyers"
    innocent_reasons = ["New framework agreement", "Company won a national catalogue listing"]

    def run(self, session, ctx):
        q = defaultdict(lambda: defaultdict(set))
        for c in frame(session, ctx)["contracts"]:
            if c["supplier"] is not None and c["award"] and c["buyer"] is not None:
                q[c["supplier"]][(c["award"].year, (c["award"].month - 1) // 3)].add(c["buyer"])
        for sup, quarters in q.items():
            keys = sorted(quarters)
            for i, cur in enumerate(keys):
                prev = keys[i - 1] if i else None
                gap = (cur[0] * 4 + cur[1]) - (prev[0] * 4 + prev[1]) if prev else 99
                a = len(quarters[prev]) if prev and gap <= 2 else 0
                b = len(quarters[cur])
                if b >= 5 and b >= 4 * max(a, 1):
                    yield {"fingerprint": fingerprint(sup, cur), "entity_ids": [sup], "strength": 0.3,
                           "metrics": {"quarter": f"{cur[0]}Q{cur[1] + 1}", "buyers_before": a, "buyers_now": b},
                           "summary": f"Went from {a} to {b} public buyers in one quarter"}
