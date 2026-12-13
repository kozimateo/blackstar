"""T03: threshold splitting: (a) bunching just under legal limits (McCrary-style density ratio per buyer);
(b) splits: same buyer + supplier + CPV within 90 days, each part under the limit, together over it."""
from collections import defaultdict
from datetime import timedelta

from detectors._calendar import thresholds
from detectors._frame import docs, frame
from detectors.base import Detector, fingerprint, register

OPEN = {"open", "restricted", "dialogue", "innovation"}


@register
class T03ThresholdSplitting(Detector):
    id, family, version = "T03", "T", "1.0"
    record_types = {"contract"}
    description = "Contracts bunched just under a legal limit, or one purchase split into parts under the limit"
    innocent_reasons = ["Regular small orders of consumables", "Separate needs that happen to be similar"]
    WINDOW = 90

    def run(self, session, ctx):
        F = frame(session, ctx)
        groups = defaultdict(list)
        by_buyer = defaultdict(list)
        for c in F["contracts"]:
            if c["value"] and c["award"] and c["buyer"] is not None:
                by_buyer[(c["country"], c["buyer"])].append(c)
                # only contracts that skipped open competition can be parts of a split (lots of one open
                # tender are not splitting)
                if c["supplier"] is not None and c["proc"] not in OPEN:
                    groups[(c["buyer"], c["supplier"], (c["cpv"] or "")[:3])].append(c)
        # (b) splits
        done = set()
        for (buyer, sup, cpv3), cs in groups.items():
            cs.sort(key=lambda c: c["award"])
            T = sorted(thresholds(cs[0]["country"]))
            for limit in T:  # smallest limit first: report each set of parts once, against the regime it stayed in
                i = 0
                while i < len(cs):
                    window = [c for c in cs[i:] if c["award"] - cs[i]["award"] <= timedelta(days=self.WINDOW)]
                    parts, seen_t = [], set()
                    for c in window:
                        if 0.5 * limit <= c["value"] < limit and (c["tender"] is None or c["tender"] not in seen_t):
                            parts.append(c)
                            seen_t.add(c["tender"])
                    total = sum(c["value"] for c in parts)
                    key = frozenset(c["id"] for c in parts)
                    if len(parts) >= 2 and total >= limit and not any(key <= k for k in done):
                        done.add(key)
                        yield {"fingerprint": fingerprint("split", buyer, sup, cpv3, limit, parts[0]["id"]),
                               "entity_ids": [buyer, sup], "refs": {"contracts": [c["id"] for c in parts]},
                               "strength": 0.9 if len(parts) >= 3 else 0.8, "value_eur": total, "event_date": parts[-1]["award"],
                               "metrics": {"limit": limit, "parts": len(parts), "total": round(total, 2),
                                           "values": [round(c["value"], 2) for c in parts], "days": (parts[-1]["award"] - parts[0]["award"]).days},
                               "evidence_doc_ids": docs(*[c["doc"] for c in parts]),
                               "summary": f"{len(parts)} contracts with the same supplier for the same kind of work, each under "
                                          f"the €{limit:,.0f} limit, together €{total:,.0f} within {self.WINDOW} days"}
                        i += len(window)
                    else:
                        i += 1
        # (a) bunching per buyer
        for (cc, buyer), cs in by_buyer.items():
            for limit in thresholds(cc):
                below = sum(0.9 * limit <= c["value"] < limit for c in cs)
                above = sum(limit <= c["value"] < 1.1 * limit for c in cs)
                ratio = below / max(above, 1)
                if below >= 8 and ratio >= 4:
                    yield {"fingerprint": fingerprint("bunch", buyer, limit), "entity_ids": [buyer],
                           "strength": 0.7 if ratio >= 8 else 0.6, "value_eur": sum(c["value"] for c in cs if 0.9 * limit <= c["value"] < limit),
                           "event_date": max(c["award"] for c in cs),
                           "metrics": {"limit": limit, "just_below": below, "just_above": above, "ratio": round(ratio, 1)},
                           "baseline": {"expected_ratio": "about 1 (smooth distribution)"},
                           "summary": f"{below} contracts just under the €{limit:,.0f} limit vs {above} just over it"}
