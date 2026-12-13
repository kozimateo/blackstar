"""X01: Benford's law on first digits per buyer (n >= 500), MAD (Nigrini): > 0.015 nonconformity. Supporting only."""
import math
from collections import Counter, defaultdict

from detectors._frame import frame
from detectors.base import Detector, fingerprint, register

EXPECTED = {d: math.log10(1 + 1 / d) for d in range(1, 10)}


@register
class X01Benford(Detector):
    id, family, version = "X01", "X", "1.0"
    record_types = {"contract"}
    description = "First digits of this buyer's contract values don't follow Benford's law"
    innocent_reasons = ["Price lists and fixed fees distort digits", "Thresholds create clusters"]

    def run(self, session, ctx):
        by = defaultdict(list)
        for c in frame(session, ctx)["contracts"]:
            if c["value"] and c["value"] >= 10 and c["buyer"] is not None:
                by[c["buyer"]].append(int(str(int(c["value"]))[0]))
        for buyer, digits in by.items():
            if len(digits) < 500:
                continue
            cnt = Counter(digits)
            mad = sum(abs(cnt[d] / len(digits) - EXPECTED[d]) for d in range(1, 10)) / 9
            if mad > 0.015:
                yield {"fingerprint": fingerprint(buyer), "entity_ids": [buyer], "strength": 0.2 if mad > 0.03 else 0.1,
                       "metrics": {"mad": round(mad, 4), "n": len(digits), "observed": {d: round(cnt[d] / len(digits), 3) for d in range(1, 10)}},
                       "baseline": {"nonconformity_above": 0.015, "expected": {d: round(v, 3) for d, v in EXPECTED.items()}},
                       "summary": f"Contract values' first digits deviate from Benford's law (MAD {mad:.3f}, n={len(digits)})"}
