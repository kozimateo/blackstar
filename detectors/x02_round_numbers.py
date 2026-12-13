"""X02: too many round numbers for a buyer vs the country rate. Supporting only."""
from collections import defaultdict

from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


def is_round(v):
    return v >= 1000 and (v % 1000 == 0 if v < 100_000 else v % 10_000 == 0)


@register
class X02RoundNumbers(Detector):
    id, family, version = "X02", "X", "1.0"
    record_types = {"contract"}
    description = "An unusual share of this buyer's contracts are round amounts"
    innocent_reasons = ["Fixed-fee services and grants are naturally round"]

    def run(self, session, ctx):
        by, cc_all = defaultdict(list), defaultdict(list)
        for c in frame(session, ctx)["contracts"]:
            if c["value"] and c["buyer"] is not None:
                r = is_round(c["value"])
                by[(c["country"], c["buyer"])].append(r)
                cc_all[c["country"]].append(r)
        tot = {cc: (sum(v), len(v)) for cc, v in cc_all.items()}
        base = {}
        for (cc, buyer), rs in by.items():
            share = sum(rs) / len(rs)
            rest = (tot[cc][0] - sum(rs), tot[cc][1] - len(rs))
            base[cc] = rest[0] / rest[1] if rest[1] else 0
            if len(rs) >= 30 and share >= 0.2 and share > 3 * max(base.get(cc, 0), 0.01):
                yield {"fingerprint": fingerprint(buyer), "entity_ids": [buyer], "strength": 0.1,
                       "metrics": {"round_share": round(share, 3), "n": len(rs)}, "baseline": {"country_share": round(base.get(cc, 0), 3)},
                       "summary": f"{share:.0%} of this buyer's contract values are round numbers (country: {base.get(cc, 0):.0%})"}
