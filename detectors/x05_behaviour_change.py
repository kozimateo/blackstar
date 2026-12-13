"""X05: change point in a buyer's single-bid rate; stronger if it lines up with a new head (position start)."""
from collections import defaultdict

import numpy as np

from core.models import Position
from detectors._frame import COMPETITIVE, frame
from detectors.base import Detector, fingerprint, register


@register
class X05BehaviourChange(Detector):
    id, family, version = "X05", "X", "1.0"
    record_types = {"contract", "position"}
    description = "This buyer's single-bid rate jumped at a point in time"
    innocent_reasons = ["Market change (e.g. a supplier left)", "New procurement rules"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        q = defaultdict(lambda: defaultdict(list))
        for c in F["contracts"]:
            if c["proc"] in COMPETITIVE and c["proc"] is not None and c["n_bidders"] is not None and c["award"] and c["buyer"] is not None:
                q[c["buyer"]][(c["award"].year, (c["award"].month - 1) // 3)].append(c["n_bidders"] == 1)
        starts = defaultdict(list)
        for p in session.query(Position):
            if p.start:
                starts[F["cluster"].get(p.body_id)].append((p.start.year, (p.start.month - 1) // 3, p.role))
        for buyer, quarters in q.items():
            keys = sorted(quarters)
            if len(keys) < 8:
                continue
            rates = np.array([np.mean(quarters[k]) for k in keys])
            best = None
            for i in range(3, len(keys) - 2):
                diff = rates[i:].mean() - rates[:i].mean()
                if best is None or diff > best[1]:
                    best = (i, diff)
            i, diff = best
            n_after = sum(len(quarters[k]) for k in keys[i:])
            if diff >= 0.3 and n_after >= 10:
                k = keys[i]
                head = [s for s in starts.get(buyer, []) if abs((s[0] * 4 + s[1]) - (k[0] * 4 + k[1])) <= 1]
                yield {"fingerprint": fingerprint(buyer, k), "entity_ids": [buyer], "strength": 0.5 if head else 0.3,
                       "metrics": {"from_quarter": f"{k[0]}Q{k[1] + 1}", "rate_before": round(float(rates[:i].mean()), 2),
                                   "rate_after": round(float(rates[i:].mean()), 2), "new_head": head[0][2] if head else None},
                       "summary": f"Single-bid rate jumped from {rates[:i].mean():.0%} to {rates[i:].mean():.0%} from {k[0]}Q{k[1] + 1}"
                                  + (f", when a new {head[0][2]} took office" if head else "")}
