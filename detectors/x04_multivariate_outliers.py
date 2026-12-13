"""X04: isolation forest on contract features (value, tender days, bidders, growth, supplier age); top 1%."""
import numpy as np
from sklearn.ensemble import IsolationForest

from detectors._company import cluster_attrs, d
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class X04MultivariateOutliers(Detector):
    id, family, version = "X04", "X", "1.0"
    record_types = {"contract"}
    description = "Contract looks unlike others on several features at once"
    innocent_reasons = ["Unusual but legitimate project"]

    def run(self, session, ctx):
        cs = [c for c in frame(session, ctx)["contracts"] if c["value"]]
        if len(cs) < 200:
            return
        ages = {}
        rows = []
        for c in cs:
            if c["supplier"] not in ages:
                inc = d(cluster_attrs(session, c["supplier"]).get("incorporation_date")) if c["supplier"] else None
                ages[c["supplier"]] = inc
            inc = ages[c["supplier"]]
            rows.append([np.log1p(max(c["value"], 0)),
                         (c["deadline"] - c["pub"]).days if c["deadline"] and c["pub"] else 30,
                         c["n_bidders"] if c["n_bidders"] is not None else 3,
                         (c["v1"] / c["v0"]) if c["v0"] and c["v1"] else 1.0,
                         (c["award"] - inc).days / 365 if inc and c["award"] else 10])
        X = np.array(rows, dtype=float)
        model = IsolationForest(n_estimators=150, contamination=0.01, random_state=0).fit(X)
        scores = -model.score_samples(X)
        cut = np.quantile(scores, 0.99)
        for c, s, x in zip(cs, scores, rows):
            if s >= cut:
                yield {"fingerprint": fingerprint(c["id"]), "entity_ids": [c["buyer"], c["supplier"]], "refs": {"contract": c["id"]},
                       "strength": 0.3, "value_eur": c["value"], "event_date": c["award"],
                       "metrics": {"anomaly_score": round(float(s), 3), "features": dict(zip(
                           ["log_value", "tender_days", "bidders", "growth", "supplier_age_years"], [round(v, 2) for v in x]))},
                       "summary": "Unusual combination of value, timing, competition and supplier age"}
