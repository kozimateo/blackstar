"""X03: spikes in a buyer's monthly spending (robust z > 3 after removing the month-of-year pattern)."""
from collections import defaultdict

import numpy as np

from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class X03SpendingSpikes(Detector):
    id, family, version = "X03", "X", "1.0"
    record_types = {"contract"}
    description = "A month where this buyer spent far more than usual"
    innocent_reasons = ["One large planned project", "EU funding deadlines"]

    def run(self, session, ctx):
        by = defaultdict(lambda: defaultdict(float))
        for c in frame(session, ctx)["contracts"]:
            if c["value"] and c["award"] and c["buyer"] is not None:
                by[c["buyer"]][(c["award"].year, c["award"].month)] += c["value"]
        for buyer, months in by.items():
            if len(months) < 12:
                continue
            keys = sorted(months)
            v = np.log1p(np.array([months[k] for k in keys]))
            moy = defaultdict(list)
            for k, x in zip(keys, v):
                moy[k[1]].append(x)
            resid = np.array([x - (np.median(moy[k[1]]) if len(moy[k[1]]) >= 3 else np.median(v)) for k, x in zip(keys, v)])
            med = float(np.median(resid))
            mad = float(np.median(np.abs(resid - med))) * 1.4826
            if mad == 0:
                continue
            for k, r in zip(keys, resid):
                z = (r - med) / mad
                if z > 3:
                    yield {"fingerprint": fingerprint(buyer, k), "entity_ids": [buyer], "strength": 0.4 if z > 5 else 0.2,
                           "value_eur": months[k], "metrics": {"month": f"{k[0]}-{k[1]:02d}", "robust_z": round(float(z), 2),
                                                               "spent": round(months[k], 2)},
                           "summary": f"Spending in {k[0]}-{k[1]:02d} was far above this buyer's normal (z={z:.1f})"}
