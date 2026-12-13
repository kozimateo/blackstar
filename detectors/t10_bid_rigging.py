"""T10: bid rigging: the same group bids together with the winner rotating; losing bids tightly clustered (CV < 2%);
bids a fixed percentage above each other."""
from collections import Counter, defaultdict

import numpy as np

from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class T10BidRigging(Detector):
    id, family, version = "T10", "T", "1.0"
    record_types = {"bid"}
    description = "Signs of a cartel: rotating winners, cover bids clustered together"
    innocent_reasons = ["Few qualified firms in a regulated market", "Prices set by a public price list"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        groups = defaultdict(list)
        for tid, bs in F["bids"].items():
            t = F["tenders"].get(tid) or {}
            firms = frozenset(b["bidder"] for b in bs if b["bidder"] is not None)
            if len(firms) >= 3:
                groups[(t.get("buyer"), firms)].append((tid, bs))
        for (buyer, firms), items in groups.items():
            if len(items) < 4:
                continue
            winners = Counter(next((b["bidder"] for b in bs if b["won"]), None) for _, bs in items)
            rotating = len([w for w in winners if w in firms]) >= min(3, len(firms)) and max(winners.values()) <= 0.6 * len(items)
            cvs, ratios = [], []
            for _, bs in items:
                win = next((b["amount"] for b in bs if b["won"]), None)
                losing = [b["amount"] for b in bs if not b["won"] and b["amount"]]
                if win and len(losing) >= 2:
                    cvs.append(float(np.std(losing) / np.mean(losing)))
                    ratios += [round(x / win, 3) for x in losing]
            tight = cvs and float(np.median(cvs)) < 0.02
            fixed = ratios and Counter(ratios).most_common(1)[0][1] >= len(items)
            if rotating and (tight or fixed):
                yield {"fingerprint": fingerprint(buyer, sorted(firms)), "entity_ids": sorted(firms) + [buyer],
                       "refs": {"tenders": [t for t, _ in items]}, "strength": 0.9 if tight and fixed else 0.75,
                       "value_eur": sum((F["tenders"].get(t) or {}).get("value") or 0 for t, _ in items),
                       "event_date": max((F["tenders"].get(t) or {}).get("pub") for t, _ in items),
                       "metrics": {"tenders": len(items), "winners": {str(k): v for k, v in winners.items()},
                                   "median_losing_cv": round(float(np.median(cvs)), 4) if cvs else None,
                                   "repeated_ratio": Counter(ratios).most_common(1)[0] if ratios else None},
                       "summary": f"The same {len(firms)} firms bid together in {len(items)} tenders, taking turns to win; "
                                  f"losing bids are almost identical"}
