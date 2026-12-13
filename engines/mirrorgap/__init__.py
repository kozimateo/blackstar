"""W1 Mirror Gap: smuggling, sanctions-dodging and mis-invoicing signals from official trade statistics.

Data: Eurostat Comext (DS-045409, EU trade by HS2-4-6 and CN8, monthly and annual, free, no key). UN Comtrade adds the
partner side for non-EU countries when COMTRADE_API_KEY is set (optional; skipped and logged without it).
MG01 mirror gap: what country A says it exported to B vs what B says it imported from A (imports are valued CIF, so
exports are raised by 7% before comparing); flagged above the pair/product 95th percentile and above €10M.
MG02 transit spike: EU exports of Common High Priority items (the battlefield list, 50 HS6 codes) to a transit country
×3 above its 2021 monthly average (pre-sanctions baseline), over the last 12 months.
MG03 unit price: € per kg to one partner far from the median € per kg of the same product to all partners
(×5 or ÷5, value ≥ €1M): a mis-invoicing signal.
Official trade data lags by months and classifications differ, so the data's age and the innocent reasons are always
shown."""
import json
import logging
import statistics
from datetime import date
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("engines.mirrorgap")
COMEXT = "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409"
EU27 = ["AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IT", "LT", "LU", "LV",
        "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"]
TRANSIT = {"AM": "Armenia", "KG": "Kyrgyzstan", "KZ": "Kazakhstan", "GE": "Georgia", "AE": "United Arab Emirates",
           "TR": "Türkiye", "UZ": "Uzbekistan", "TJ": "Tajikistan", "AZ": "Azerbaijan", "MN": "Mongolia", "XS": "Serbia"}   # Comext codes (Serbia = XS)
REFERENCE = {"RU": "Russia (sanctioned)", "BY": "Belarus (sanctioned)", "US": "United States (reference)", "CH": "Switzerland (reference)"}
CIF_FOB = 1.07
# CHP codes created in HS2022: their 2021 baseline comes from the HS2017 code they were split from (WCO correlation
# table). The old code is wider (e.g. 854140 also held solar cells and LEDs), so the baseline is high and the ratio low:
# conservative, never a false spike.
HS2017_BASE = {"880730": ["880330"], "852589": ["852580"], "854149": ["854140"], "854151": ["854150"], "854159": ["854150"],
               "854800": ["854890"]}
HS2 = [f"{i:02d}" for i in range(1, 98) if i != 77]


@lru_cache(maxsize=1)
def chp():
    return json.loads((Path(__file__).parent / "data" / "chp.json").read_text())


def _jsonstat(j):
    """[(dims dict, value)] from a Eurostat JSON-stat response."""
    ids, sizes = j["id"], j["size"]
    idx = {d: {v: k for k, v in j["dimension"][d]["category"]["index"].items()} for d in ids}
    out = []
    for flat, v in (j.get("value") or {}).items():
        flat, coords = int(flat), []
        for s in reversed(sizes):
            coords.append(flat % s)
            flat //= s
        coords = dict(zip(ids, reversed(coords)))
        out.append(({d: idx[d][coords[d]] for d in ids}, v))
    return out


def comext(params, transport=None, retries=3):
    import time
    from ingest.http import client
    with client(transport, timeout=180) as c:
        for k in range(retries):
            r = c.get(COMEXT, params=list(params) + [("format", "JSON")])
            if r.status_code == 200:
                return _jsonstat(r.json())
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(10 * (k + 1))
                continue
            log.info("comext %s: %s", r.status_code, r.text[:200])
            return []
    return []


def _store(session, rows, freq):
    from core.models import TradeFlow
    n = 0
    reps = {d["reporter"] for d, _ in rows}
    have = {(t.reporter, t.partner, t.product, t.flow, t.period): t for t in
            session.query(TradeFlow).filter(TradeFlow.reporter.in_(reps), TradeFlow.freq == freq)} if reps else {}
    for d, v in rows:
        key = (d["reporter"], d["partner"], d["product"], d["flow"], d["time"], d["indicators"])
        tf = have.get((key[0], key[1], key[2], int(key[3]), key[4]))
        if not tf:
            tf = TradeFlow(reporter=key[0], partner=key[1], product=key[2], flow=int(key[3]), period=key[4], freq=freq, source="comext")
            session.add(tf)
            have[(key[0], key[1], key[2], int(key[3]), key[4])] = tf
        if key[5] == "VALUE_IN_EUROS":
            tf.value_eur = float(v)
        else:
            tf.qty_kg = float(v) * (100 if "100KG" in key[5] else 1)
        n += 1
    session.flush()
    return n


def sync_chp(session, partners=None, transport=None):
    """Monthly EU exports of every CHP item to the transit and reference countries (value and quantity)."""
    codes = [i["hs6"] for i in chp()["items"]]
    codes += sorted({o for c in codes for o in HS2017_BASE.get(c, [])})
    n = 0
    for p in partners or (list(TRANSIT) + list(REFERENCE)):
        params = [("reporter", "EU"), ("partner", p), ("flow", "2"), ("freq", "M"), ("indicators", "VALUE_IN_EUROS"), ("indicators", "QUANTITY_IN_100KG")] + \
                 [("product", c) for c in codes]
        n += _store(session, comext(params, transport), "M")
        session.commit()
    return n


def sync_mirror(session, reporters=None, years=(2023, 2024), transport=None):
    """Annual HS2 trade between EU members, both directions as each reporter declares it."""
    n = 0
    for rep in reporters or EU27:
        params = [("reporter", rep), ("flow", "1"), ("flow", "2"), ("freq", "A"), ("indicators", "VALUE_IN_EUROS")] + \
                 [("partner", p) for p in EU27 if p != rep] + [("product", h) for h in HS2] + [("time", str(y)) for y in years]
        n += _store(session, comext(params, transport), "A")
        session.commit()
    return n


# ---------------------------------------------------------------- analysis
def mirror_gaps(session, year, min_eur=10e6):
    """For each (exporter A, importer B, product): A's declared exports vs B's declared imports from A."""
    from core.models import TradeFlow
    rows = session.query(TradeFlow).filter(TradeFlow.freq == "A", TradeFlow.period == str(year), TradeFlow.value_eur.isnot(None)).all()
    exp = {(r.reporter, r.partner, r.product): r.value_eur for r in rows if r.flow == 2}
    imp = {(r.partner, r.reporter, r.product): r.value_eur for r in rows if r.flow == 1}   # keyed as (exporter, importer, product)
    out = []
    for k in set(exp) | set(imp):
        x, m = exp.get(k, 0.0), imp.get(k, 0.0)
        if max(x, m) < 1e6:
            continue
        gap = m - x * CIF_FOB
        out.append({"exporter": k[0], "importer": k[1], "product": k[2], "exports_declared": x, "imports_declared": m,
                    "gap": gap, "gap_ratio": (m - x * CIF_FOB) / max(x * CIF_FOB, m, 1)})
    # 95th percentile of |gap ratio| per product (across pairs)
    by_prod = {}
    for g in out:
        by_prod.setdefault(g["product"], []).append(abs(g["gap_ratio"]))
    p95 = {p: sorted(v)[int(0.95 * (len(v) - 1))] for p, v in by_prod.items() if len(v) >= 10}
    for g in out:
        g["p95"] = p95.get(g["product"])
        g["flag"] = bool(g["p95"] is not None and abs(g["gap_ratio"]) > g["p95"] and abs(g["gap"]) >= min_eur)
    return sorted(out, key=lambda g: -abs(g["gap"]))


def transit_spikes(session, partners=None, factor=3.0, min_eur=1e6, last_n=12):
    """CHP exports per partner and HS6: 2021 monthly average vs the last 12 months with data."""
    from core.models import TradeFlow
    labels = {i["hs6"]: (i["tier"], i["label"]) for i in chp()["items"]}
    old_codes = {o for v in HS2017_BASE.values() for o in v} - set(labels)
    q = session.query(TradeFlow).filter(TradeFlow.freq == "M", TradeFlow.reporter == "EU", TradeFlow.flow == 2, TradeFlow.value_eur.isnot(None))
    series = {}
    for r in q:
        series.setdefault((r.partner, r.product), {})[r.period] = r.value_eur
    latest = max((p for s in series.values() for p in s), default=None)
    if not latest:
        return []
    months = sorted({p for s in series.values() for p in s if p <= latest})
    recent = [m for m in months if m > "2021-12"][-last_n:]
    out = []
    for (partner, prod), s in series.items():
        if partners and partner not in partners:
            continue
        if prod in old_codes:
            continue
        base = sum(s.get(f"2021-{m:02d}", 0.0) for m in range(1, 13)) / 12
        note = None
        if base == 0 and prod in HS2017_BASE:
            olds = [series.get((partner, o), {}) for o in HS2017_BASE[prod]]
            base = sum(o.get(f"2021-{m:02d}", 0.0) for o in olds for m in range(1, 13)) / 12
            note = "2021 baseline from HS2017 " + "+".join(HS2017_BASE[prod]) + " (wider code)"
        now = sum(s.get(m, 0.0) for m in recent) / max(1, len(recent))
        ratio = now / base if base > 0 else (float("inf") if now > 0 else 0)
        out.append({"partner": partner, "partner_name": TRANSIT.get(partner) or REFERENCE.get(partner), "product": prod,
                    "tier": labels.get(prod, ("", ""))[0], "label": labels.get(prod, ("", ""))[1], "baseline_2021_month": round(base),
                    "recent_month": round(now), "ratio": round(ratio, 2) if ratio != float("inf") else None, "period": f"{recent[0]}..{recent[-1]}" if recent else None,
                    "annual_extra_eur": round((now - base) * 12), "baseline_note": note,
                    "flag": partner in TRANSIT and now * 12 >= min_eur and (ratio == float("inf") or ratio >= factor)})
    return sorted(out, key=lambda r: -(r["annual_extra_eur"]))


def unit_prices(session, year=None, min_eur=1e6, factor=5.0):
    """€/kg of EU exports of each CHP item to each partner vs the median €/kg of that item across partners."""
    from core.models import TradeFlow
    q = session.query(TradeFlow).filter(TradeFlow.freq == "M", TradeFlow.reporter == "EU", TradeFlow.flow == 2,
                                        TradeFlow.value_eur.isnot(None), TradeFlow.qty_kg > 0)
    year = year or max((r.period[:4] for r in session.query(TradeFlow.period).filter(TradeFlow.freq == "M", TradeFlow.qty_kg > 0)), default=str(date.today().year - 1))
    agg = {}
    for r in q.filter(TradeFlow.period.like(f"{year}-%")):
        a = agg.setdefault((r.partner, r.product), [0.0, 0.0])
        a[0] += r.value_eur
        a[1] += r.qty_kg
    med = {}
    for (p, prod), (v, kg) in agg.items():
        med.setdefault(prod, []).append(v / kg)
    med = {k: statistics.median(v) for k, v in med.items() if len(v) >= 4}
    out = []
    for (p, prod), (v, kg) in agg.items():
        if prod not in med or v < min_eur:
            continue
        upk = v / kg
        r = upk / med[prod]
        out.append({"partner": p, "product": prod, "year": year, "value_eur": round(v), "kg": round(kg), "eur_per_kg": round(upk, 2),
                    "median_eur_per_kg": round(med[prod], 2), "ratio": round(r, 2), "flag": r >= factor or r <= 1 / factor})
    return sorted(out, key=lambda x: -abs(__import__("math").log(x["ratio"])))
