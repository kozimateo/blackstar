"""W8 Double Dip: the same project funded twice.

Data: international aid activities (IATI, via the d-portal open query API), World Bank projects (search API), EU
cohesion projects (Kohesio, already loaded). Projects are matched by place (within 500 m when both have precise
coordinates, otherwise the same place name), by description (TF-IDF cosine similarity of titles and descriptions),
by overlapping years and by implementer.
DD01 the same site and scope funded by two or more donors in overlapping years; DD02 the same implementer reporting the
same results to several donors; DD03 total funding far above the Fair Price estimate (M3).
Co-financing is common and legitimate, and pass-through money (donor A funds donor B's programme) is reported twice in
IATI by design: such pairs are marked and kept weak."""
import logging
import math
import re
import time
from datetime import date, timedelta

log = logging.getLogger("engines.doubledip")
DPORTAL = "https://d-portal.org/q.json"
WB = "https://search.worldbank.org/api/v2/projects"
EPOCH = date(1970, 1, 1)


def _day(v):
    try:
        return EPOCH + timedelta(days=int(float(v)))
    except (TypeError, ValueError):
        return None


def sync_iati(session, country, max_rows=20000, transport=None):
    from core.models import AidProject
    from ingest.http import client
    have = {k for (k,) in session.query(AidProject.ref).filter(AidProject.source == "iati")}
    n = 0
    with client(transport, timeout=120) as c:
        locs = {}
        for off in range(0, max_rows, 1000):
            r = c.get(DPORTAL, params={"from": "act,location", "country_code": country, "limit": 1000, "offset": off})
            rows = r.json().get("rows", []) if r.status_code == 200 else []
            for x in rows:
                prec = x.get("location_precision")
                locs.setdefault(x["aid"], []).append((x.get("location_name"), _f(x.get("location_latitude")), _f(x.get("location_longitude")), prec))
            if len(rows) < 1000:
                break
            time.sleep(1)
        for off in range(0, max_rows, 500):
            r = c.get(DPORTAL, params={"from": "act,country", "country_code": country, "limit": 500, "offset": off})
            rows = r.json().get("rows", []) if r.status_code == 200 else []
            for x in rows:
                if x["aid"] in have:
                    continue
                have.add(x["aid"])
                lo = locs.get(x["aid"], [])
                precise = [l for l in lo if l[1] is not None and str(l[3]) in ("1", "2") and not (float(l[1]).is_integer() and float(l[2]).is_integer())]
                session.add(AidProject(source="iati", ref=x["aid"][:160], funder=(x.get("reporting") or "")[:200], country=country,
                                       funder_group=(x.get("funder_ref") or x.get("reporting_ref") or "")[:40] or None,
                                       title=(x.get("title") or "")[:1000], description=(x.get("description") or "")[:8000],
                                       start=_day(x.get("day_start")), end=_day(x.get("day_end")), amount_eur=_f(x.get("commitment_eur")) or _f(x.get("spend_eur")),
                                       place=", ".join(sorted({l[0] for l in lo if l[0] and l[0] != "None"}))[:300] or None,
                                       lat=precise[0][1] if precise else None, lon=precise[0][2] if precise else None,
                                       url=f"https://d-portal.org/ctrack.html#view=act&aid={x['aid']}"))
                n += 1
            session.commit()
            if len(rows) < 500:
                break
            time.sleep(1)
    return n


def _f(v):
    try:
        return float(v) if v not in (None, "", "None") else None
    except (TypeError, ValueError):
        return None


def sync_worldbank(session, country, transport=None):
    from core.models import AidProject
    from engines.fairprice import to_eur
    from ingest.http import client
    have = {k for (k,) in session.query(AidProject.ref).filter(AidProject.source == "worldbank")}
    n = 0
    with client(transport, timeout=120) as c:
        for off in range(0, 2000, 200):
            r = c.get(WB, params={"format": "json", "countrycode_exact": country, "rows": 200, "os": off,
                                  "fl": "id,project_name,boardapprovaldate,closingdate,totalamt,impagency,project_abstract,locations,url"})
            projects = (r.json().get("projects") or {}) if r.status_code == 200 else {}
            for pid, p in projects.items():
                if pid in have:
                    continue
                ab = p.get("project_abstract")
                ab = ab.get("cdata!") if isinstance(ab, dict) else (ab or "")
                start = (p.get("boardapprovaldate") or "")[:10] or None
                try:
                    end = re.sub(r" .*", "", p.get("closingdate") or "")
                    m_, d_, y_ = end.split("/")
                    end = date(int(y_), int(m_), int(d_))
                except ValueError:
                    end = None
                usd = _f((p.get("totalamt") or "").replace(",", ""))
                yr = int(start[:4]) if start else 2020
                locs = p.get("locations") or []
                session.add(AidProject(source="worldbank", ref=pid, funder="World Bank", funder_group="WB", country=country, title=(p.get("project_name") or "")[:1000],
                                       description=(ab or "")[:8000], start=date.fromisoformat(start) if start else None, end=end,
                                       amount_eur=to_eur(usd, "USD", yr) if usd else None, implementer=(p.get("impagency") or "")[:300] or None,
                                       place=", ".join(sorted({l.get("geoLocName") for l in locs if l.get("geoLocName")}))[:300] or None,
                                       url=p.get("url")))
                n += 1
            session.commit()
            if len(projects) < 200:
                break
            time.sleep(1)
    return n


def _overlap(a, b):
    if not (a.start and b.start):
        return False
    ae, be = a.end or a.start + timedelta(days=3 * 365), b.end or b.start + timedelta(days=3 * 365)
    return a.start <= be and b.start <= ae


def _dist(a, b):
    if None in (a.lat, a.lon, b.lat, b.lon):
        return None
    return math.hypot((a.lat - b.lat) * 111_320, (a.lon - b.lon) * 111_320 * math.cos(math.radians(a.lat)))


def _places(p):
    return {w for w in re.findall(r"[A-Za-zÀ-ž]{4,}", p.place or "") if w.lower() not in {"moldova", "republic", "country", "national", "nationwide"}}


def _passthrough(a, b):
    """One funder named inside the other's title/description (donor A funds donor B's programme)."""
    def names(p):
        f = (p.funder or "").lower()
        return {w for w in re.findall(r"[a-z]{3,}", f) if w not in {"the", "for", "and", "bank", "agency", "fund", "development", "international"}} | ({"ebrd"} if "reconstruction and development" in f else set())
    ta, tb = (a.title + " " + (a.description or "")[:500]).lower(), (b.title + " " + (b.description or "")[:500]).lower()
    return any(n in tb for n in names(a)) or any(n in ta for n in names(b))


def candidates(session, country, min_sim=0.45):
    """Pairs of projects from different funders: text similarity, overlapping years, same place or implementer."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    from core.models import AidProject
    ps = [p for p in session.query(AidProject).filter(AidProject.country == country)
          if (p.title or "").strip() and len(p.description or "") >= 150]   # generic budget lines without a description can't be compared
    if len(ps) < 2:
        return []
    docs = [(p.title or "") + " " + (p.title or "") + " " + (p.description or "")[:3000] for p in ps]
    vec = TfidfVectorizer(sublinear_tf=True, ngram_range=(1, 2), min_df=1, max_df=0.3 if len(docs) >= 20 else 1.0, stop_words="english")
    X = vec.fit_transform(docs)
    S = cosine_similarity(X, dense_output=False).tocoo()
    out = []
    for i, j, s in zip(S.row, S.col, S.data):
        if i >= j or s < min_sim:
            continue
        a, b = ps[i], ps[j]
        if (a.funder or "").lower() == (b.funder or "").lower() or (a.funder_group and a.funder_group == b.funder_group) or not _overlap(a, b):
            continue
        d = _dist(a, b)
        same_place = (d is not None and d <= 500) or bool(_places(a) & _places(b))
        from rapidfuzz import fuzz
        same_impl = bool(a.implementer and b.implementer and fuzz.token_set_ratio(a.implementer, b.implementer) >= 90)
        out.append({"a": a.id, "b": b.id, "sim": round(float(s), 3), "dist_m": round(d) if d is not None else None, "same_place": same_place,
                    "same_implementer": same_impl, "passthrough": _passthrough(a, b),
                    "funders": [a.funder, b.funder], "titles": [a.title[:160], b.title[:160]], "years": [str(a.start), str(a.end), str(b.start), str(b.end)],
                    "amounts_eur": [a.amount_eur, b.amount_eur], "urls": [a.url, b.url]})
    return sorted(out, key=lambda r: -r["sim"])


def fair_total(session, p):
    """M3 check for one project: quantity read from its description and the fair-price 90th percentile × quantity."""
    from core.models import PriceObs
    from engines import fairprice as fp
    for cat in ("road", "building"):
        q = fp.extract_quantity((p.title or "") + "\n" + (p.description or ""), cat)
        if not q or q[2] < 0.55:
            continue
        comps = [o.unit_price_real for o in session.query(PriceObs).filter(PriceObs.category == cat, PriceObs.unit_price_real.isnot(None),
                                                                            PriceObs.quantity.between(q[0] / 3, q[0] * 3), PriceObs.confidence >= 0.5)]
        if len(comps) < fp.MIN_COMPARABLES:
            return None
        comps.sort()
        return {"category": cat, "quantity": q[0], "unit": q[1], "quote": q[3], "fair_p90_unit": comps[int(0.9 * (len(comps) - 1))],
                "fair_p90_total": comps[int(0.9 * (len(comps) - 1))] * q[0], "n_comp": len(comps)}
    return None
