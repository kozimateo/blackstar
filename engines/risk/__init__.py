"""M7 Risk Forecast ("corruption weather"): where to watch in the next 90 days. It never flags a person: the unit is a
public buyer (and its region), the target is the flag rate of the buyer's new contracts in the next 90 days.

Features per buyer and month: past flag rate (12 months), spending volume and its growth, share of direct /
negotiated awards and of urgent procedures, EU cohesion money starting in the buyer's region in the next 6 months,
elections in the next 6 months (official calendar), change of leadership (a new holder of a public position at that
body in the last 6 months, from Power Map positions), month of year. Model: gradient-boosted trees, validated
walk-forward (trained only on earlier months, tested on later ones). Each forecast is explained with SHAP values."""
import logging
import math
from collections import defaultdict
from datetime import date, timedelta

log = logging.getLogger("engines.risk")
ELECTIONS = {  # official national/local/European election days (GR: ypes.gr, CY: elections.gov.cy)
    "GR": ["2019-05-26", "2019-07-07", "2023-05-21", "2023-06-25", "2023-10-08", "2023-10-15", "2024-06-09", "2027-06-30"],
    "CY": ["2019-05-26", "2021-05-30", "2023-02-05", "2023-02-12", "2024-06-09", "2026-05-24"],
}
FEATURES = ["flag_rate_12m", "flags_12m", "contracts_3m", "log_value_3m", "growth", "direct_share_12m", "urgent_share_12m",
            "eu_funds_6m", "election_6m", "leader_change_6m", "month"]
LABELS = {"flag_rate_12m": "past flag rate", "flags_12m": "flags in the last year", "contracts_3m": "contracts in the last 3 months",
          "log_value_3m": "spending in the last 3 months", "growth": "spending growth", "direct_share_12m": "share of direct/negotiated awards",
          "urgent_share_12m": "share of urgent procedures", "eu_funds_6m": "EU funds starting in the region", "election_6m": "election in the next 6 months",
          "leader_change_6m": "new leadership in the last 6 months", "month": "time of year"}


def _months(a, b):
    out, d = [], date(a.year, a.month, 1)
    while d <= b:
        out.append(d)
        d = date(d.year + (d.month // 12), d.month % 12 + 1, 1)
    return out


def _add(d, days):
    return d + timedelta(days=days)


def build(session, min_contracts=20, start=date(2019, 1, 1), end=None):
    """Feature rows: one per (buyer, month). Target = flagged share of the buyer's contracts in the next 90 days."""
    from core.models import Contract, Entity, Flag, ProjectSite, Tender
    end = end or date.today()
    flagged = defaultdict(int)
    for (refs,) in session.query(Flag.refs).filter(Flag.family == "T"):
        cid = (refs or {}).get("contract")
        if isinstance(cid, int):
            flagged[cid] += 1
    tenders = {t.id: t for t in session.query(Tender.id, Tender.procedure, Tender.urgency)}
    by_buyer = defaultdict(list)
    for c in session.query(Contract.id, Contract.buyer_id, Contract.award_date, Contract.value_eur, Contract.tender_id, Contract.country).filter(
            Contract.buyer_id.isnot(None), Contract.award_date.isnot(None)):
        by_buyer[c.buyer_id].append(c)
    buyers = {b: cs for b, cs in by_buyer.items() if len(cs) >= min_contracts}
    ents = {e.id: e for e in session.query(Entity).filter(Entity.id.in_(list(buyers)))} if buyers else {}
    funds = defaultdict(list)
    for ps in session.query(ProjectSite.country, ProjectSite.start_date, ProjectSite.funded_amount).filter(ProjectSite.start_date.isnot(None)):
        funds[ps.country].append((ps.start_date, ps.funded_amount or 0))
    leaders = _leader_changes(session, ents)
    rows = []
    for b, cs in buyers.items():
        cs.sort(key=lambda c: c.award_date)
        country = cs[0].country
        for m in _months(max(start, cs[0].award_date), end):
            past12 = [c for c in cs if _add(m, -365) <= c.award_date < m]
            past3 = [c for c in cs if _add(m, -91) <= c.award_date < m]
            nxt = [c for c in cs if m <= c.award_date < _add(m, 90)]
            if len(past12) < 3:
                continue
            v3 = sum(c.value_eur or 0 for c in past3)
            v12 = sum(c.value_eur or 0 for c in past12)
            procs = [tenders.get(c.tender_id) for c in past12 if c.tender_id in tenders]
            row = {"buyer_id": b, "buyer": ents[b].canonical_name if b in ents else str(b), "city": ((ents[b].attrs or {}).get("city") if b in ents else None),
                   "country": country, "month": m,
                   "flag_rate_12m": sum(1 for c in past12 if flagged.get(c.id)) / len(past12), "flags_12m": sum(flagged.get(c.id, 0) for c in past12),
                   "contracts_3m": len(past3), "log_value_3m": math.log1p(v3), "growth": (v3 * 4) / v12 if v12 else 0.0,
                   "direct_share_12m": sum(1 for t in procs if t and (t.procedure or "") in ("direct", "negotiated")) / max(1, len(procs)),
                   "urgent_share_12m": sum(1 for t in procs if t and t.urgency) / max(1, len(procs)),
                   "eu_funds_6m": math.log1p(sum(a for d, a in funds.get(country, []) if m <= d < _add(m, 182))),
                   "election_6m": int(any(m <= date.fromisoformat(e) < _add(m, 182) for e in ELECTIONS.get(country, []))),
                   "leader_change_6m": int(any(_add(m, -182) <= d < m for d in leaders.get(b, []))), "month_of_year": m.month,
                   "n_next": len(nxt), "target": (sum(1 for c in nxt if flagged.get(c.id)) / len(nxt)) if nxt else None}
            row["month"] = m
            rows.append(row)
    return rows


def _leader_changes(session, ents):
    """Start dates of public positions at bodies whose name matches a buyer (mayors, ministers, heads of bodies)."""
    from core.models import Position
    out = defaultdict(list)
    ids = set(ents)
    for p in session.query(Position.body_id, Position.start).filter(Position.start.isnot(None), Position.body_id.isnot(None)):
        if p.body_id in ids:
            out[p.body_id].append(p.start)
    return out


def _X(rows):
    import numpy as np
    return np.array([[r[f] if f != "month" else r["month_of_year"] for f in FEATURES] for r in rows], dtype=float)


MIN_NEXT = 3          # a target from 1-2 contracts is noise
BLENDS = (0.0, 0.25, 0.5, 0.75, 1.0)


def _model():
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(max_iter=150, learning_rate=0.04, max_depth=3, min_samples_leaf=40, l2_regularization=1.0, random_state=1)


def walk_forward(rows, test_starts=None, horizon_months=3):
    """Train on months before T, test on [T, T+3 months); repeat. Also tests blends of the model with persistence
    (the buyer's own past flag rate) and reports which weight ranked buyers best. Returns metrics per window."""
    import numpy as np
    from scipy.stats import spearmanr
    rows = [r for r in rows if r["target"] is not None and r["n_next"] >= MIN_NEXT]
    months = sorted({r["month"] for r in rows})
    if not months:
        return {}
    test_starts = test_starts or [m for m in months if m.month in (1, 4, 7, 10) and m >= date(2022, 1, 1) and m <= months[-1] - timedelta(days=120)]
    res = []
    for T in test_starts:
        tr = [r for r in rows if r["month"] < _add(T, -90)]          # targets of training rows end before T
        te = [r for r in rows if T <= r["month"] < _add(T, 31 * horizon_months)]
        if len(tr) < 200 or len(te) < 50:
            continue
        m = _model()
        m.fit(_X(tr), [r["target"] for r in tr], sample_weight=[r["n_next"] for r in tr])
        pm = m.predict(_X(te))
        y = np.array([r["target"] for r in te])
        base = np.array([r["flag_rate_12m"] for r in te])
        k = max(1, len(te) // 10)
        row = {"test_from": str(T), "train_rows": len(tr), "test_rows": len(te), "overall_flag_rate": round(float(y.mean()), 3),
               "spearman_baseline_past_rate": round(float(spearmanr(base, y).correlation), 3)}
        for w in BLENDS:
            p = w * pm + (1 - w) * base
            top = np.argsort(-p)[:k]
            row[f"spearman_w{w}"] = round(float(spearmanr(p, y).correlation), 3)
            row[f"lift_top10_w{w}"] = round(float(y[top].mean() / max(1e-9, y.mean())), 2)
        res.append(row)
    if not res:
        return {"windows": []}
    mean = lambda k: round(sum(r[k] for r in res) / len(res), 3)
    best = max(BLENDS, key=lambda w: mean(f"spearman_w{w}"))
    return {"windows": res, "model_weight": best, "mean_spearman_model_only": mean("spearman_w1.0"), "mean_spearman_baseline": mean("spearman_baseline_past_rate"),
            "mean_spearman_chosen": mean(f"spearman_w{best}"), "mean_lift_top10_chosen": mean(f"lift_top10_w{best}")}


def forecast(session, rows=None, weight=None):
    """Fit on all labelled history, forecast the latest month for every buyer, explain with SHAP. The model is blended
    with persistence (past flag rate) using the weight that ranked best in the walk-forward test. Stores RiskForecast."""
    import numpy as np
    from core.models import RiskForecast
    rows = rows if rows is not None else build(session)
    if weight is None:
        weight = walk_forward(rows).get("model_weight", 0.5)
    lab = [r for r in rows if r["target"] is not None and r["n_next"] >= MIN_NEXT and r["month"] < _add(date.today(), -90)]
    if len(lab) < 100:
        return 0
    m = _model()
    m.fit(_X(lab), [r["target"] for r in lab], sample_weight=[r["n_next"] for r in lab])
    latest = {}
    for r in rows:
        if r["buyer_id"] not in latest or r["month"] > latest[r["buyer_id"]]["month"]:
            latest[r["buyer_id"]] = r
    cur = list(latest.values())
    X = _X(cur)
    pm = m.predict(X)
    p = weight * pm + (1 - weight) * X[:, 0]
    try:
        import shap
        sv = shap.TreeExplainer(m).shap_values(X)
    except Exception as e:  # noqa: BLE001
        log.info("SHAP unavailable (%s); using single-feature substitution", e)
        med = np.median(_X(lab), axis=0)
        sv = np.zeros_like(X)
        for j in range(X.shape[1]):
            X2 = X.copy()
            X2[:, j] = med[j]
            sv[:, j] = pm - m.predict(X2)
    sv = np.asarray(sv) * weight
    sv[:, 0] += (1 - weight) * (X[:, 0] - float(np.mean([r["flag_rate_12m"] for r in lab])))   # persistence part
    hi, md = np.quantile(p, 0.9), np.quantile(p, 0.6)
    session.query(RiskForecast).delete()
    for r, pv, s in zip(cur, p, sv):
        reasons = sorted(((FEATURES[j], float(s[j])) for j in range(len(FEATURES))), key=lambda t: -abs(t[1]))[:4]
        session.add(RiskForecast(buyer_id=r["buyer_id"], buyer=r["buyer"][:300], country=r["country"], city=(r["city"] or "")[:120] or None,
                                 month=r["month"], predicted=float(pv), level="high" if pv >= hi else "medium" if pv >= md else "low",
                                 reasons=[{"feature": f, "label": LABELS[f], "effect": round(v, 4), "value": round(float(r[f] if f != "month" else r["month_of_year"]), 3)} for f, v in reasons],
                                 model=f"m7-hgb-1 w={weight}"))
    session.flush()
    return len(cur)


def geocode(session, levels=("high", "medium"), limit=400):
    """Place each forecast on the map at its buyer's town (town centroid via Nominatim, cached)."""
    from core.models import RiskForecast
    from ingest.disruptions import gr_place
    n = 0
    for f in session.query(RiskForecast).filter(RiskForecast.level.in_(levels), RiskForecast.lat.is_(None), RiskForecast.city.isnot(None)).limit(limit):
        q = f"{f.city}, {'Greece' if f.country == 'GR' else 'Cyprus' if f.country == 'CY' else f.country}"
        lat, lon = gr_place(q)
        if lat is not None:
            f.lat, f.lon = lat, lon
            n += 1
    session.flush()
    return n


def run(session, geocode_places=True):
    """Monthly job: rebuild features, walk-forward validation (saved for the page), forecast, map positions."""
    import json
    from pathlib import Path
    from core import config
    rows = build(session)
    wf = walk_forward(rows)
    d = Path(config.DATA_DIR) / "risk"
    d.mkdir(parents=True, exist_ok=True)
    (d / "walk_forward.json").write_text(json.dumps(wf, default=str))
    n = forecast(session, rows, weight=wf.get("model_weight", 0.5))
    g = geocode(session) if geocode_places else 0
    return {"rows": len(rows), "forecasts": n, "geocoded": g, **{k: v for k, v in wf.items() if k != "windows"}}
