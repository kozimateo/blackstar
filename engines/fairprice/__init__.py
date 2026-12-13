"""M3 Fair Price Engine: what it should have cost.

1. Comparables: contract-award notices from TED (whole EU) for roads, buildings and laptops (start set in the spec).
2. Quantity: pulled from the lot description (km, m², devices) by multilingual patterns with a confidence score (the
   quote it was read from is kept). Tender documents and bills of quantities behind national portals are not read yet.
3. Normalisation: euros of 2025 (Eurostat HICP), then divided by the country's price level for that kind of good
   (Eurostat PLI: civil engineering, non-residential buildings, electrical/optical equipment; EU27 = 100); non-euro
   values converted with Eurostat annual exchange rates. Terrain class per NUTS3 from elevation (Open-Meteo, Copernicus
   DEM) for roads and buildings.
4. Model per category: gradient-boosted quantile regression (median, 75th, 90th percentile) of log real unit price on
   quantity, sub-type (CPV), terrain, year, procedure and number of bids. Predictions are out-of-fold (a contract is
   never in the model that judges it).
5. Comparables shown on the case page: same category and sub-type, quantity within ×3. Fewer than 15 = information
   only, no flag (spec caution)."""
import json
import logging
import math
import re
import time
from datetime import date
from functools import lru_cache
from pathlib import Path

from core import config

log = logging.getLogger("engines.fairprice")
API = "https://api.ted.europa.eu/v3/notices/search"
ESTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
BASE_YEAR = 2025
MIN_COMPARABLES = 15
# sanity band for a real (2025, EU27-level) unit price: outside it the lot almost surely mixes other items or the
# quantity was misread, so the observation is kept but not used (confidence set to 0)
PLAUSIBLE = {"laptop": (150, 12_000), "road": (15_000, 25_000_000), "building": (150, 12_000)}

CATS = {
    "laptop": {"label": "Laptops", "unit": "device", "unit_label": "€ per laptop", "ppp": "A050102",
               "cpv": ["30213100", "30213000", "30213300"], "q": (3, 200_000)},
    "road": {"label": "Roads", "unit": "km", "unit_label": "€ per km", "ppp": "A050203",
             "cpv": ["45233000", "45233100", "45233110", "45233120", "45233130", "45233140", "45233141", "45233142",
                     "45233200", "45233220", "45233222", "45233223", "45233252"], "q": (0.2, 400)},
    "building": {"label": "Buildings", "unit": "m2", "unit_label": "€ per m²", "ppp": "A050202",
                 "cpv": ["45210000", "45213150", "45214000", "45214100", "45214200", "45214210", "45214220", "45214230",
                         "45214400", "45214600", "45215000", "45215100", "45215140", "45215200", "45215210"], "q": (150, 120_000)},
}
SUBTYPE = {  # readable sub-types (the model's main categorical feature)
    "45233110": "motorway", "45233100": "highway/road construction", "45233120": "road construction",
    "45233130": "highway works", "45233140": "roadworks", "45233141": "road maintenance", "45233142": "road repair",
    "45233200": "road surfacing", "45233220": "surface work", "45233222": "paving and asphalting",
    "45233223": "resurfacing", "45233252": "street surfacing", "45233000": "roads (general)",
    "45214000": "school/education building", "45214100": "kindergarten", "45214200": "school", "45214210": "primary school",
    "45214220": "secondary school", "45214230": "special school", "45214400": "university building",
    "45214600": "research building", "45215000": "health building", "45215100": "health facility",
    "45215140": "hospital", "45215200": "social services building", "45215210": "subsidised housing",
    "45213150": "office block", "45210000": "building (general)",
    "30213100": "laptop", "30213000": "personal computer", "30213300": "desktop computer"}
FIELDS = ["publication-number", "publication-date", "notice-title", "description-lot", "result-value-notice",
          "result-value-cur-notice", "buyer-name", "buyer-country", "buyer-city", "classification-cpv", "procedure-type",
          "place-of-performance", "received-submissions-type-val", "received-submissions-type-code", "winner-name",
          "total-value", "total-value-cur", "title-lot", "result-value-lot", "result-value-cur-lot"]
ISO3 = {"AUT": "AT", "BEL": "BE", "BGR": "BG", "HRV": "HR", "CYP": "CY", "CZE": "CZ", "DNK": "DK", "EST": "EE",
        "FIN": "FI", "FRA": "FR", "DEU": "DE", "GRC": "GR", "HUN": "HU", "IRL": "IE", "ITA": "IT", "LVA": "LV",
        "LTU": "LT", "LUX": "LU", "MLT": "MT", "NLD": "NL", "POL": "PL", "PRT": "PT", "ROU": "RO", "SVK": "SK",
        "SVN": "SI", "ESP": "ES", "SWE": "SE", "NOR": "NO", "ISL": "IS", "CHE": "CH", "MKD": "MK", "SRB": "RS",
        "ALB": "AL", "MNE": "ME", "TUR": "TR"}
ESTAT_GEO = {"GR": "EL"}


def _dir():
    p = Path(config.DATA_DIR) / "fairprice"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------- quantity extraction
NUM = r"(?<![\w/.\-])(\d{1,3}(?:[.\s ,]\d{3})+|\d+(?:[.,]\d+)?)(?![/\-]\d)"
LAPTOP_W = (r"(?:laptop\w*|notebook\w*|ноутбук\w*|лаптоп\w*|преносим\w*\s+компют\w*|portátil\w*|portatil\w*|"
            r"ordinateurs?\s+portables?|portables?|φορητ\w*(?:\s+(?:ηλεκτρονικ\w*\s+)?υπολογιστ\w*|\s+η/υ)?|"
            r"kannettav\w*(?:\s+tietokone\w*)?|bärbar\w*\s+dator\w*|bærbar\w*\s+(?:computer\w*|pc)|draagbare\s+computers?|"
            r"nešiojam\w*\s+kompiuter\w*|klēpjdator\w*|sülearvut\w*|prijenosn\w*\s+računal\w*|prenosn\w*\s+računalnik\w*|"
            r"přenosn\w*\s+počítač\w*|prenosn\w*\s+počítač\w*|hordozható\s+számítógép\w*|komputer\w*\s+przenośn\w*|"
            r"computador\w*\s+portáte\w*|computer\s+portatil\w*|tragbare\w*\s+computer\w*)")
PCS_W = r"(?:pcs|pieces|units?|τεμ\w*|buc\w*|szt\w*|ks|kpl|st(?:k|ück)\w*|pz\w*|unid\w*|uds|stuks|vnt|gab|tk|kom\w*|db)\.?"
NOT_QTY_AFTER = re.compile(r"^\s*(?:%|gb|tb|mb|ghz|mhz|hz|inch|in\b|\"|”|''|cm|mm|kg|w\b|wh|v\b|lei|eur|€|ron|pln|czk|"
                           r"huf|bgn|ευρώ|euro|η/?μ|ημέρ|days?|zile|dni|mois|months?|μήν|years?|έτ|ans?\b|core|thread|bit)", re.I)
KM_RE = re.compile(NUM + r"\s*(?:km|χλμ\.?|χιλιόμετρ\w*|χιλιομ\.?|kilomet\w*|километ\w*|км)\b", re.I)
M2_RE = re.compile(NUM + r"\s*(?:m2|m²|μ2|μ²|τ\.?\s?μ\.?|τμ\b|sq\.?\s?m\b|square\s+met\w*|mq\b|metri\s+quadrat\w*|"
                   r"mètres?\s+carrés?|metros?\s+cuadrados?|quadratmeter\w*|qm\b|m\^2|кв\.?\s?м|négyzetméter\w*|"
                   r"metrów\s+kwadratowych|metr\w*\s+kwadrat\w*|neliömet\w*|kvadratmet\w*|vierkante\s+meter\w*)", re.I)
LAPTOP_BEFORE = re.compile(NUM + r"(?:\s*(?:x|τεμ\w*\.?|pcs\.?|buc\w*\.?|szt\.?|ks\.?|st\.?|×))?\s+(?:\w+\s+){0,3}?" + LAPTOP_W, re.I)
LAPTOP_AFTER = re.compile(LAPTOP_W + r"[^.;\n\d]{0,40}?(?:[:x×(]\s*)" + NUM + r"\s*" + PCS_W, re.I)
LANES_RE = re.compile(r"(?:(\d)\s*(?:lanes?|λωρίδ\w*|benzi|fahrstreifen|spur\w*|voies|carriles|corsie|pasy))", re.I)


def _num(s, decimal_ok=True):
    s = s.replace(" ", " ").strip()
    if re.fullmatch(r"\d{1,3}(?:[.\s ,]\d{3})+", s):
        if decimal_ok and re.fullmatch(r"\d{1,3}[.,]\d{3}", s) and s.startswith("0"):
            return float(s.replace(",", "."))
        return float(re.sub(r"[.\s ,]", "", s))
    return float(s.replace(",", "."))


def _quote(text, m):
    a, b = max(0, m.start() - 50), min(len(text), m.end() + 30)
    return re.sub(r"\s+", " ", text[a:b]).strip()


def extract_quantity(text, cat):
    """(quantity, unit, confidence 0..1, quote) or None. Ambiguous texts (two different quantities) get a low score."""
    if not text:
        return None
    lo, hi = CATS[cat]["q"]
    found = []
    if cat == "laptop":
        for rx, conf in ((LAPTOP_BEFORE, 0.85), (LAPTOP_AFTER, 0.8)):
            for m in rx.finditer(text):
                g = next(x for x in m.groups() if x and re.match(r"\d", x))
                tail = text[m.end(m.groups().index(g) + 1):m.end(m.groups().index(g) + 1) + 8]
                if NOT_QTY_AFTER.match(tail) and rx is LAPTOP_BEFORE:
                    continue
                try:
                    q = _num(g, decimal_ok=False)
                except ValueError:
                    continue
                if q != int(q) or not lo <= q <= hi or 1990 <= q <= 2035 and not re.search(PCS_W, m.group(0), re.I):
                    continue
                found.append((q, conf, _quote(text, m)))
    else:
        rx = KM_RE if cat == "road" else M2_RE
        for m in rx.finditer(text):
            try:
                q = _num(m.group(1))
            except ValueError:
                continue
            if lo <= q <= hi:
                found.append((q, 0.8, _quote(text, m)))
    if not found:
        return None
    qs = sorted({f[0] for f in found})
    unit = CATS[cat]["unit"]
    if len(qs) == 1:
        q, conf, quote = found[0]
        return q, unit, conf, quote
    if cat == "laptop" and len(qs) <= 3:
        # several lines (e.g. 40 laptops + 10 laptops for teachers): add them, lower confidence
        return sum(qs), unit, 0.5, " | ".join(f[2] for f in found[:3])[:300]
    if cat != "laptop" and qs[-1] >= 3 * sum(qs[:-1]):
        q = qs[-1]
        return q, unit, 0.55, next(f[2] for f in found if f[0] == q)
    return max(qs), unit, 0.3, found[0][2]


# ---------------------------------------------------------------- reference data (Eurostat, terrain)
def _estat(dataset, params, transport=None):
    from ingest.http import client
    key = dataset + "_" + "_".join(f"{k}-{v}" for k, v in sorted(params.items()))
    p = _dir() / f"estat_{re.sub(r'[^A-Za-z0-9_-]', '', key)}.json"
    if p.exists() and time.time() - p.stat().st_mtime < 30 * 86400:
        return json.loads(p.read_text())
    with client(transport, timeout=120) as c:
        r = c.get(ESTAT + dataset, params={**params, "format": "JSON"})
        r.raise_for_status()
    j = r.json()
    p.write_text(json.dumps(j))
    return j


def _jsonstat(j, dims):
    """{(dim values...): value} for a Eurostat JSON-stat 2.0 response."""
    ids, sizes = j["id"], j["size"]
    idx = {d: {v: k for k, v in j["dimension"][d]["category"]["index"].items()} for d in ids}
    out = {}
    for flat, v in j.get("value", {}).items():
        flat, coords = int(flat), []
        for s in reversed(sizes):
            coords.append(flat % s)
            flat //= s
        coords = dict(zip(ids, reversed(coords)))
        out[tuple(idx[d][coords[d]] for d in dims)] = v
    return out


@lru_cache(maxsize=1)
def hicp():
    j = _estat("prc_hicp_aind", {"coicop": "CP00", "unit": "INX_A_AVG"})
    return _jsonstat(j, ["geo", "time"])


@lru_cache(maxsize=8)
def pli(ppp_cat):
    j = _estat("prc_ppp_ind", {"na_item": "PLI_EU27_2020", "ppp_cat": ppp_cat})
    return _jsonstat(j, ["geo", "time"])


@lru_cache(maxsize=1)
def fx():
    j = _estat("ert_bil_eur_a", {"statinfo": "AVG"})
    return _jsonstat(j, ["currency", "time"])


def _nearest(table, geo, year):
    for dy in (0, -1, 1, -2, 2, -3, 3):
        v = table.get((geo, str(year + dy)))
        if v:
            return v
    return None


def to_eur(value, currency, year):
    if not value or not currency or currency == "EUR":
        return value
    r = _nearest(fx(), currency, year)
    return value / r if r else None


def real_price(value_eur, country, year, cat):
    """Value in 2025 euros at EU27 price level. Returns (real, factor) or (None, None) without reference data."""
    geo = ESTAT_GEO.get(country, country)
    h_y, h_b = _nearest(hicp(), geo, year), _nearest(hicp(), geo, BASE_YEAR)
    lvl = _nearest(pli(CATS[cat]["ppp"]), geo, year) or _nearest(pli("GDP"), geo, year)
    if not (h_y and h_b and lvl):
        return None, None
    f = (h_b / h_y) / (lvl / 100.0)
    return value_eur * f, f


def terrain_for_nuts(codes, transport=None):
    """{nuts3: 'flat'|'hilly'|'mountain'} from the elevation spread (10th-90th percentile) of up to 25 points inside
    each NUTS3 region (Open-Meteo elevation API, Copernicus DEM 90 m, CC BY 4.0). Cached on disk."""
    from shapely.geometry import Point
    from engines.sat import regions
    from ingest.http import client
    p = _dir() / "terrain_nuts3.json"
    cache = json.loads(p.read_text()) if p.exists() else {}
    todo = sorted({c for c in codes if c and len(c) == 5 and c not in cache})
    if todo:
        if regions._load(3) is None:
            regions.fetch(3, transport)
        _, geoms, ids = regions._load(3)
        gi = dict(zip(ids, geoms))
        with client(transport, timeout=60) as c:
            for code in todo:
                g = gi.get(code)
                if g is None:
                    cache[code] = None
                    continue
                x0, y0, x1, y1 = g.bounds
                pts = [(y0 + (y1 - y0) * (i + .5) / 7, x0 + (x1 - x0) * (k + .5) / 7) for i in range(7) for k in range(7)]
                pts = [q for q in pts if g.contains(Point(q[1], q[0]))][:25] or [(g.representative_point().y, g.representative_point().x)]
                try:
                    r = c.get("https://api.open-meteo.com/v1/elevation", params={
                        "latitude": ",".join(f"{a:.4f}" for a, _ in pts), "longitude": ",".join(f"{b:.4f}" for _, b in pts)})
                    if r.status_code == 429:   # daily quota: keep what we have, terrain stays "unknown" for the rest
                        log.warning("elevation API quota reached; terrain unknown for %d regions", len(todo))
                        break
                    el = sorted(e for e in r.json().get("elevation", []) if e is not None)
                except Exception as e:  # noqa: BLE001
                    log.info("elevation %s failed: %s", code, e)
                    continue
                if not el:
                    continue
                spread = el[int(len(el) * .9) - 1 if len(el) > 1 else 0] - el[int(len(el) * .1)]
                cache[code] = "flat" if spread < 150 else "hilly" if spread < 600 else "mountain"
                time.sleep(0.25)
        p.write_text(json.dumps(cache))
    return cache


# ---------------------------------------------------------------- comparables from TED
def _search(c, query, page, limit=250):
    for attempt in range(6):
        try:
            r = c.post(API, json={"query": query, "fields": FIELDS, "limit": limit, "page": page, "scope": "ALL"})
        except Exception as e:  # noqa: BLE001  (connection resets happen on long runs)
            log.info("TED request failed (%s), retrying", e)
            time.sleep(15 * (attempt + 1))
            continue
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(10 * (attempt + 1))
            continue
        r.raise_for_status()
        j = r.json()
        return j.get("notices") or [], j.get("totalNoticeCount") or 0
    raise RuntimeError("TED unavailable")


def _first(v):
    if isinstance(v, list):
        return v[0] if v else None
    if isinstance(v, dict):
        for lang in ("eng", "ENG"):
            if v.get(lang):
                return _first(v[lang])
        return _first(next(iter(v.values()), None))
    return v


def _texts(v):
    """All description texts of a notice: {lang: [lot texts]} → (number of lots, joined text in original + English)."""
    if not isinstance(v, dict) or not v:
        return 0, ""
    lots = max(len(x) if isinstance(x, list) else 1 for x in v.values())
    parts = []
    for lang, x in v.items():
        parts.extend(x if isinstance(x, list) else [x])
    return lots, "\n".join(str(p) for p in parts)[:8000]


def parse_notice(n, cat):
    """A TED award notice → list of price observations (one per lot when lots, lot values and lot descriptions line
    up; the notice as a whole when it has one lot). Empty when it can't be priced."""
    d = n.get("description-lot")
    vals = n.get("result-value-lot") or []
    if isinstance(d, dict) and d and isinstance(vals, list) and len(vals) > 1:
        lang, texts = next(iter(d.items()))
        titles = (n.get("title-lot") or {}).get(lang) if isinstance(n.get("title-lot"), dict) else None
        if isinstance(texts, list) and len(texts) == len(vals):
            out = []
            curs = n.get("result-value-cur-lot") or []
            for i, (t, v) in enumerate(zip(texts, vals)):
                one = dict(n, **{"description-lot": {lang: [t]}, "result-value-notice": v, "title-lot": None,
                                 "result-value-cur-notice": curs[i] if i < len(curs) else _first(curs),
                                 "notice-title": (titles[i] if titles and i < len(titles) else _first(n.get("notice-title")))})
                o = _parse_one(one, cat)
                if o:
                    o["source_key"] += f"/lot{i + 1}"
                    o["confidence"] = round(o["confidence"] * 0.85, 2)
                    out.append(o)
            return out
        return []
    o = _parse_one(n, cat)
    return [o] if o else []


def _parse_one(n, cat):
    lots, text = _texts(n.get("description-lot"))
    title = _first(n.get("notice-title")) or ""
    title_lots = n.get("title-lot") or {}
    if lots > 1 or (isinstance(title_lots, dict) and max((len(v) for v in title_lots.values() if isinstance(v, list)), default=1) > 1):
        return None
    val, cur_field = n.get("result-value-notice"), "result-value-cur-notice"
    if val in (None, [], ""):  # notices before eForms (2023 and older) carry only the total value and the title
        val, cur_field = n.get("total-value"), "total-value-cur"
    try:
        val = float(_first(val)) if val not in (None, [], "") else None
    except (TypeError, ValueError):
        val = None
    if not val or val <= 0:
        return None
    q = extract_quantity(title + "\n" + text, cat)
    if not q:
        return None
    if not text:  # title only, lot structure unknown
        q = (q[0], q[1], round(q[2] * 0.75, 2), q[3])
    pub = str(n.get("publication-date") or "")[:10]
    year = int(pub[:4]) if pub[:4].isdigit() else None
    cur = (_first(n.get(cur_field)) or "EUR").upper()
    country = ISO3.get(str(_first(n.get("buyer-country")) or "").upper(), str(_first(n.get("buyer-country")) or "")[:2])
    cpvs = n.get("classification-cpv") or []
    cpv = next((x for x in cpvs if x in CATS[cat]["cpv"]), cpvs[0] if cpvs else None)
    nuts = next((x for x in (n.get("place-of-performance") or []) if isinstance(x, str) and len(x) == 5 and x[:2].isalpha()), None)
    nb = _first(n.get("received-submissions-type-val"))
    try:
        nb = int(nb) if nb is not None else None
    except (TypeError, ValueError):
        nb = None
    lanes = LANES_RE.search(text) if cat == "road" else None
    return {"source_key": f"ted:{n.get('publication-number')}", "category": cat, "cpv": cpv, "quantity": q[0], "unit": q[1],
            "confidence": q[2], "quote": q[3][:400], "value": val, "currency": cur, "year": year,
            "pub_date": pub or None, "country": country, "nuts": nuts, "buyer_name": (_first(n.get("buyer-name")) or "")[:300],
            "city": (_first(n.get("buyer-city")) or "")[:120], "procedure": _first(n.get("procedure-type")), "n_bids": nb,
            "winner": (_first(n.get("winner-name")) or "")[:300], "title": title[:500],
            "lanes": int(lanes.group(1)) if lanes else None}


def fetch(session, cat, years, countries=None, transport=None, max_pages=60, pause=2.0):
    """Load priced award notices for one category and years from TED into price_obs. Returns counts."""
    from core.models import PriceObs
    from ingest.http import client
    cpv = " ".join(CATS[cat]["cpv"])
    seen = {k for (k,) in session.query(PriceObs.source_key)}   # a notice can carry CPVs of two categories: price it once
    got = kept = 0
    with client(transport, timeout=120) as c:
        for y in years:
            q = f"classification-cpv IN ({cpv}) AND notice-type IN (can-standard can-social can-desg) " \
                f"AND publication-date>={y}0101 AND publication-date<={y}1231"
            if countries:
                q += " AND buyer-country IN (" + " ".join(countries) + ")"
            for page in range(1, max_pages + 1):
                notices, total = _search(c, q, page)
                got += len(notices)
                for o in (x for n in notices for x in parse_notice(n, cat)):
                    if o["source_key"] in seen:
                        continue
                    seen.add(o["source_key"])
                    session.add(PriceObs(**{k: v for k, v in o.items() if k not in ("value", "currency", "lanes", "pub_date")},
                                         value_orig=o["value"], currency=o["currency"], pub_date=date.fromisoformat(o["pub_date"]) if o["pub_date"] else None,
                                         extra={"lanes": o["lanes"]} if o["lanes"] else None))
                    kept += 1
                session.commit()
                log.info("%s %s page %s: %s/%s notices, kept %s", cat, y, page, page * 250, total, kept)
                if page * 250 >= min(total, 15000) or not notices:
                    break
                time.sleep(pause)
    return {"notices": got, "priced": kept}


def normalise(session, cat=None):
    """Fill value_eur, unit_price, unit_price_real and terrain for observations that lack them."""
    from core.models import PriceObs
    q = session.query(PriceObs).filter(PriceObs.unit_price_real.is_(None))
    if cat:
        q = q.filter(PriceObs.category == cat)
    obs = q.all()
    terr = terrain_for_nuts({o.nuts for o in obs if o.category in ("road", "building") and o.nuts}) if obs else {}
    n = 0
    for o in obs:
        if o.year is None:
            continue
        o.value_eur = to_eur(o.value_orig, o.currency, o.year)
        if not o.value_eur or not o.quantity:
            continue
        o.unit_price = o.value_eur / o.quantity
        o.unit_price_real, _ = real_price(o.unit_price, o.country, o.year, o.category)
        lo, hi = PLAUSIBLE[o.category]
        if o.unit_price_real and not lo <= o.unit_price_real <= hi:
            o.extra = {**(o.extra or {}), "implausible": True, "confidence_was": o.confidence}
            o.confidence = 0.0
        o.terrain = terr.get(o.nuts) if o.nuts else None
        n += 1
    session.commit()
    return n


# ---------------------------------------------------------------- model
FEATURES = ["log_q", "year", "sub", "terrain", "open_proc", "n_bids", "lanes"]


def _rows(obs):
    import numpy as np
    subs = sorted({o.cpv or "" for o in obs})
    sub_ix = {s: i for i, s in enumerate(subs)}
    X = []
    for o in obs:
        X.append([math.log(o.quantity), o.year or BASE_YEAR, sub_ix[o.cpv or ""],
                  {"flat": 0, "hilly": 1, "mountain": 2}.get(o.terrain, -1),
                  1 if (o.procedure or "").lower() in ("open", "neg-w-call", "restricted", "comp-dial") else 0,
                  o.n_bids if o.n_bids is not None else -1, (o.extra or {}).get("lanes") or -1])
    return np.array(X, dtype=float)


def fit(session, cat, min_conf=0.6, folds=5, seed=7):
    """Out-of-fold quantile predictions for every usable observation of a category; stores p50/p75/p90 and the
    comparables count. Returns a summary with calibration numbers."""
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingRegressor
    from core.models import PriceObs
    session.query(PriceObs).filter(PriceObs.category == cat).update({PriceObs.p50: None, PriceObs.p75: None, PriceObs.p90: None,
                                                                    PriceObs.n_comp: None, PriceObs.comp_median: None}, synchronize_session=False)
    obs = [o for o in session.query(PriceObs).filter(PriceObs.category == cat, PriceObs.unit_price_real.isnot(None),
                                                     PriceObs.confidence >= min_conf)]
    # drop absurd unit prices (extraction errors) before training: outside 1st-99th percentile × 5
    if len(obs) < 40:
        return {"category": cat, "n": len(obs), "note": "too few observations"}
    y_all = np.log([o.unit_price_real for o in obs])
    lo, hi = np.percentile(y_all, 1) - math.log(5), np.percentile(y_all, 99) + math.log(5)
    obs = [o for o, y in zip(obs, y_all) if lo <= y <= hi]
    X, y = _rows(obs), np.log([o.unit_price_real for o in obs])
    rng = np.random.default_rng(seed)
    fold = rng.integers(0, folds, len(obs))
    preds = np.zeros((len(obs), 3))
    cat_mask = [False, False, True, True, False, False, False]
    for k in range(folds):
        tr, te = fold != k, fold == k
        for j, a in enumerate((0.5, 0.75, 0.9)):
            m = HistGradientBoostingRegressor(loss="quantile", quantile=a, max_iter=250, learning_rate=0.06,
                                              max_leaf_nodes=15, min_samples_leaf=12, categorical_features=cat_mask,
                                              random_state=seed)
            m.fit(X[tr], y[tr])
            preds[te, j] = m.predict(X[te])
    # conformal calibration (CQR): shift each quantile so that, out of fold, the share of prices above it matches it
    for j, a in enumerate((0.5, 0.75, 0.9)):
        preds[:, j] += float(np.quantile(y - preds[:, j], a))
    preds = np.maximum.accumulate(preds, axis=1)  # keep p50 ≤ p75 ≤ p90
    # comparables: same sub-type, quantity within ×3
    by_sub = {}
    for i, o in enumerate(obs):
        by_sub.setdefault(o.cpv, []).append(i)
    for i, o in enumerate(obs):
        comp = [j for j in by_sub[o.cpv] if j != i and abs(X[j, 0] - X[i, 0]) <= math.log(3)]
        f = o.unit_price / o.unit_price_real  # back to this contract's own euros and price level
        o.p50, o.p75, o.p90 = (float(math.exp(preds[i, j]) * f) for j in range(3))
        o.n_comp = len(comp)
        o.comp_median = float(np.median([obs[j].unit_price_real for j in comp]) * f) if comp else None
        o.model_version = f"m3-{cat}-hgb-q-1"
    session.commit()
    real = np.exp(y)
    above90 = float(np.mean(y > preds[:, 2]))
    above50 = float(np.mean(y > preds[:, 0]))
    return {"category": cat, "n": len(obs), "share_above_p90": round(above90, 3), "share_above_p50": round(above50, 3),
            "median_unit_real": round(float(np.median(real)), 2), "spread_log_iqr": round(float(np.subtract(*np.percentile(y - preds[:, 0], [75, 25]))), 3)}


def backtest(session, cat, factors=(1.5, 2.0, 3.0), sample=300, seed=11):
    """Planted overpricing: take held-out observations whose real price was within the normal band, multiply the
    price by a factor and check whether F01 (above p90, ≥15 comparables) would fire. Out-of-fold predictions are
    independent of the observation's own price, so the planted price doesn't move its own benchmark."""
    import numpy as np
    from core.models import PriceObs
    obs = [o for o in session.query(PriceObs).filter(PriceObs.category == cat, PriceObs.p90.isnot(None))]
    if not obs:
        return {}
    normal = [o for o in obs if o.unit_price <= o.p90 and (o.n_comp or 0) >= MIN_COMPARABLES]
    rng = np.random.default_rng(seed)
    pick = [normal[i] for i in rng.choice(len(normal), min(sample, len(normal)), replace=False)] if normal else []
    out = {"category": cat, "observations": len(obs), "with_15_comparables": sum((o.n_comp or 0) >= MIN_COMPARABLES for o in obs),
           "false_alarm_rate": round(sum(o.unit_price > o.p90 for o in obs if (o.n_comp or 0) >= MIN_COMPARABLES) /
                                     max(1, sum((o.n_comp or 0) >= MIN_COMPARABLES for o in obs)), 3),
           "planted": {}}
    for fct in factors:
        out["planted"][f"x{fct}"] = round(sum(o.unit_price * fct > o.p90 for o in pick) / max(1, len(pick)), 3)
    out["sample"] = len(pick)
    return out


def comparables(session, o, limit=60):
    """The comparison set for a case page."""
    from core.models import PriceObs
    rows = session.query(PriceObs).filter(PriceObs.category == o.category, PriceObs.cpv == o.cpv, PriceObs.id != o.id,
                                          PriceObs.unit_price_real.isnot(None), PriceObs.quantity.between(o.quantity / 3, o.quantity * 3)).all()
    f = (o.unit_price / o.unit_price_real) if o.unit_price_real else 1
    rows.sort(key=lambda r: abs(math.log(r.quantity / o.quantity)))
    return [{"id": r.id, "country": r.country, "year": r.year, "quantity": r.quantity, "unit_price_here": round(r.unit_price_real * f, 2),
             "unit_price": round(r.unit_price, 2), "buyer": r.buyer_name, "ref": r.source_key} for r in rows[:limit]]


def overpay_index(session, cat=None, by="country", min_n=5):
    """Overpay Index: median of (price / predicted median) per country or buyer, with total € above the 90th percentile."""
    import statistics
    from core.models import PriceObs
    q = session.query(PriceObs).filter(PriceObs.p50.isnot(None))
    if cat:
        q = q.filter(PriceObs.category == cat)
    groups = {}
    for o in q:
        k = o.country if by == "country" else (o.country, o.buyer_name)
        groups.setdefault(k, []).append(o)
    out = []
    for k, os_ in groups.items():
        if len(os_) < min_n:
            continue
        ratios = [o.unit_price / o.p50 for o in os_]
        over = sum((o.unit_price - o.p90) * o.quantity for o in os_ if o.unit_price > o.p90 and (o.n_comp or 0) >= MIN_COMPARABLES)
        out.append({"key": k if by == "country" else k[1], "country": k if by == "country" else k[0], "n": len(os_),
                    "index": round(statistics.median(ratios), 2), "above_p90": sum(o.unit_price > o.p90 for o in os_),
                    "over_p90_eur": round(over)})
    return sorted(out, key=lambda r: -r["index"])
