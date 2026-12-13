"""T11: winning bid at 98-100% of the (secret) estimate, repeatedly for the same supplier."""
from collections import defaultdict

from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class T11BidNearEstimate(Detector):
    id, family, version = "T11", "T", "1.0"
    record_types = {"contract", "tender"}
    description = "Supplier repeatedly wins at almost exactly the authority's estimate"
    innocent_reasons = ["Estimate published in advance", "Fixed-price services"]

    def run(self, session, ctx):
        hits = defaultdict(list)
        for c in frame(session, ctx)["contracts"]:
            if c["est"] and c["value"] and c["supplier"] is not None and c["proc"] != "direct":
                r = c["value"] / c["est"]
                if 0.98 <= r <= 1.0:
                    hits[c["supplier"]].append((c, r))
        for sup, items in hits.items():
            if len(items) >= 3:
                yield {"fingerprint": fingerprint(sup), "entity_ids": [sup] + sorted({c["buyer"] for c, _ in items if c["buyer"]}),
                       "refs": {"contracts": [c["id"] for c, _ in items]}, "strength": round(min(0.7, 0.4 + 0.05 * (len(items) - 3)), 2),
                       "value_eur": sum(c["value"] for c, _ in items), "event_date": max(c["award"] for c, _ in items if c["award"]),
                       "metrics": {"times": len(items), "ratios": [round(r, 4) for _, r in items]},
                       "summary": f"Won {len(items)} times at 98–100% of the authority's own estimate"}
