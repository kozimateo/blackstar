"""Phase 7 watchdog modules: pages and JSON APIs. Results are statistical signals on public bodies and companies;
person-level results stay in the reviewer queue (/review) until two reviewers publish them."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from products.shield.common import PAGES as SHIELD_PAGES
from web.deps import get_session

router = APIRouter()
PAGES = Path(__file__).parent / "pages"


def wpage(name):
    html = (PAGES / name).read_text()
    return HTMLResponse(html.replace("{{nav}}", (SHIELD_PAGES / "_nav.html").read_text()))


@router.get("/tools/watchdog")
def hub():
    return wpage("hub.html")


# ---------------------------------------------------------------- M3 Fair Price
@router.get("/tools/fair-price")
def fairprice_page():
    return wpage("fairprice.html")


@router.get("/api/fairprice/index")
def fairprice_index(cat: str = "road", by: str = "country", s=Depends(get_session)):
    from engines import fairprice
    if cat not in fairprice.CATS or by not in ("country", "buyer"):
        raise HTTPException(400, "unknown category")
    return {"category": cat, "unit": fairprice.CATS[cat]["unit_label"], "rows": fairprice.overpay_index(s, cat, by, min_n=5 if by == "country" else 2)}


@router.get("/api/fairprice/top")
def fairprice_top(cat: str = "road", s=Depends(get_session)):
    from core.models import PriceObs
    from engines import fairprice
    if cat not in fairprice.CATS:
        raise HTTPException(400, "unknown category")
    q = s.query(PriceObs).filter(PriceObs.category == cat, PriceObs.p90.isnot(None), PriceObs.confidence >= 0.5)
    rows = []
    for o in q:
        rows.append({"id": o.id, "buyer": o.buyer_name, "country": o.country, "year": o.year, "subtype": fairprice.SUBTYPE.get(o.cpv, o.cpv),
                     "quantity": o.quantity, "unit_price": o.unit_price, "p50": o.p50, "p90": o.p90, "n_comp": o.n_comp,
                     "ratio": o.unit_price / o.p50 if o.p50 else None, "flag": bool(o.unit_price > o.p90 and (o.n_comp or 0) >= fairprice.MIN_COMPARABLES),
                     "over_eur": (o.unit_price - o.p50) * o.quantity if o.unit_price > o.p90 else 0})
    rows.sort(key=lambda r: -(r["ratio"] or 0))
    return {"unit": fairprice.CATS[cat]["unit_label"], "n": len(rows), "rows": rows[:100]}


@router.get("/api/fairprice/obs/{oid}")
def fairprice_obs(oid: int, s=Depends(get_session)):
    from core.models import PriceObs
    from engines import fairprice
    o = s.get(PriceObs, oid)
    if not o:
        raise HTTPException(404, "not found")
    comp = fairprice.comparables(s, o)
    return {"id": o.id, "source": o.source_key, "link": f"https://ted.europa.eu/en/notice/-/detail/{o.source_key.split(':', 1)[1].split('/')[0]}" if o.source_key.startswith("ted:") else None,
            "title": o.title, "buyer": o.buyer_name, "winner": o.winner, "country": o.country, "year": o.year, "category": o.category,
            "subtype": fairprice.SUBTYPE.get(o.cpv, o.cpv), "quantity": o.quantity, "unit": o.unit, "quote": o.quote, "confidence": o.confidence,
            "value_eur": o.value_eur, "unit_price": o.unit_price, "p50": o.p50, "p75": o.p75, "p90": o.p90, "n_comp": o.n_comp,
            "terrain": o.terrain, "info_only": (o.n_comp or 0) < fairprice.MIN_COMPARABLES, "unit_label": fairprice.CATS[o.category]["unit_label"],
            "comparables": comp}


# ---------------------------------------------------------------- M2 Copy-Paste Consultants
@router.get("/tools/copy-paste")
def copypaste_page():
    return wpage("copypaste.html")


@router.get("/api/copypaste/reports")
def copypaste_list(s=Depends(get_session)):
    from core.models import ConsultReport
    rows = []
    for r in s.query(ConsultReport).order_by(ConsultReport.copied_share.desc().nullslast()):
        rows.append({"id": r.id, "title": r.title, "buyer": r.buyer_name, "supplier": r.supplier_name, "year": r.year, "pages": r.pages,
                     "copied_share": r.copied_share, "ai_score": r.ai_score, "eur_per_original_page": r.eur_per_original_page,
                     "value_eur": r.value_eur, "sources": len(r.sources or []), "complete": (r.extra or {}).get("wikipedia_complete", True)})
    return {"rows": rows}


@router.get("/api/copypaste/reports/{rid}")
def copypaste_one(rid: int, s=Depends(get_session)):
    from core.models import ConsultReport
    from engines import copypaste
    r = s.get(ConsultReport, rid)
    if not r:
        raise HTTPException(404, "not found")
    return {"id": r.id, "title": r.title, "url": r.url, "buyer": r.buyer_name, "supplier": r.supplier_name, "copied_share": r.copied_share,
            "ai_score": r.ai_score, "pages": r.pages, "words": r.words, "value_eur": r.value_eur, "eur_per_original_page": r.eur_per_original_page,
            "sources": [{k: v for k, v in x.items() if k != "runs"} for x in r.sources or []], "segments": copypaste.highlighted(r),
            "wikipedia": (r.extra or {}).get("wikipedia_requests")}


# ---------------------------------------------------------------- M6 Promise Ledger
@router.get("/tools/promises")
def promises_page():
    return wpage("promises.html")


@router.get("/api/promises")
def promises_list(country: str | None = None, org: str | None = None, status: str | None = None, s=Depends(get_session)):
    from core.models import Promise
    from engines import promises
    q = s.query(Promise)
    if country:
        q = q.filter(Promise.country == country.upper())
    if org:
        q = q.filter(Promise.org.ilike(f"%{org}%"))
    if status:
        q = q.filter(Promise.status == status)
    rows = [{"id": p.id, "said": str(p.said), "who": p.who, "org": p.org, "what": p.what, "quote": p.quote, "amount": p.amount, "currency": p.currency,
             "count": p.count, "count_noun": p.count_noun, "deadline": str(p.deadline) if p.deadline else None, "place": p.place, "status": p.status,
             "links": p.links or [], "times_announced": p.times_announced or 1, "url": p.url} for p in q.order_by(Promise.said.desc()).limit(300)]
    return {"scorecard": promises.scorecard(s, country=country.upper() if country else None)[:40], "rows": rows}


# ---------------------------------------------------------------- W1 Mirror Gap
@router.get("/tools/mirror-gap")
def mirrorgap_page():
    return wpage("mirrorgap.html")


_MG_CACHE = {}


@router.get("/api/mirrorgap")
def mirrorgap_data(s=Depends(get_session)):
    """Summary of the trade checks. Recomputed only when the trade data changes (or after an hour)."""
    import time
    from sqlalchemy import func
    from core.models import TradeFlow
    from engines import mirrorgap as mg
    latest = s.query(func.max(TradeFlow.period)).filter(TradeFlow.freq == "M", TradeFlow.value_eur.isnot(None)).scalar()
    key = (latest, s.query(func.count(TradeFlow.id)).scalar())
    if key[1] == 0:
        return {"data_to": None, "spikes": [], "reference": [], "unit_prices": [], "mirror": [], "mirror_year": None}
    hit = _MG_CACHE.get("summary")
    if hit and hit[0] == key and time.monotonic() - hit[1] < 3600:
        return hit[2]
    years = sorted({p for (p,) in s.query(TradeFlow.period).filter(TradeFlow.freq == "A").distinct()})
    spikes = mg.transit_spikes(s)
    out = {"data_to": latest, "spikes": [r for r in spikes if r["partner"] in mg.TRANSIT][:80],
           "reference": [r for r in spikes if r["partner"] in mg.REFERENCE][:20],
           "unit_prices": [r for r in mg.unit_prices(s) if r["flag"]][:50],
           "mirror": [g for g in mg.mirror_gaps(s, years[-1]) if g["flag"]][:60] if years else [], "mirror_year": years[-1] if years else None}
    _MG_CACHE["summary"] = (key, time.monotonic(), out)
    return out


@router.get("/api/mirrorgap/series")
def mirrorgap_series(partner: str, product: str, s=Depends(get_session)):
    from core.models import TradeFlow
    rows = s.query(TradeFlow).filter(TradeFlow.freq == "M", TradeFlow.reporter == "EU", TradeFlow.partner == partner[:4], TradeFlow.product == product[:10],
                                     TradeFlow.flow == 2, TradeFlow.period >= "2019-01").order_by(TradeFlow.period)
    return {"points": [{"period": r.period, "value": r.value_eur, "kg": r.qty_kg} for r in rows if r.value_eur is not None]}


# ---------------------------------------------------------------- W5 Election Fingerprint
@router.get("/tools/elections")
def elections_page():
    return wpage("elections.html")


@router.get("/api/elections")
def elections_list():
    from engines import elections
    return {"elections": [{"election": r["election"], "stations": r["stations"], "winner": r["winner"]} for r in elections.saved_all()]}


@router.get("/api/elections/{election}")
def elections_one(election: str):
    from engines import elections
    r = elections.saved(election.replace("/", ""))
    if not r:
        raise HTTPException(404, "not analysed")
    return r


# ---------------------------------------------------------------- W7 Profit Shift Radar
@router.get("/tools/profit-shift")
def profitshift_page():
    return wpage("profitshift.html")


@router.get("/api/profitshift")
def profitshift_data(year: int | None = None, s=Depends(get_session)):
    from engines import profitshift as ps
    return {"summary": ps.summary(s), "ranking": ps.ranking(s, year)[:60], "magnets": ps.magnets(s, year)[:60]}


@router.get("/api/profitshift/company")
def profitshift_company(name: str, year: int | None = None, s=Depends(get_session)):
    from engines import profitshift as ps
    rows = ps.analyse(s, company=name, year=year)
    return {"rows": sorted(rows, key=lambda d: (-d["year"], -(d["profit"] or 0)))[:400]}


# ---------------------------------------------------------------- W6 Dirty Property Map
@router.get("/tools/property")
def property_page():
    return wpage("property.html")


@router.get("/api/property")
def property_data(s=Depends(get_session)):
    from sqlalchemy import func
    from core.models import Flag, PropertyTitle
    n = s.query(func.count(PropertyTitle.id)).scalar()
    by_country = s.query(PropertyTitle.owner_country, func.count(PropertyTitle.id)).group_by(PropertyTitle.owner_country).order_by(func.count(PropertyTitle.id).desc()).limit(25).all()
    flags = [{"detector": f.detector_id, "summary": f.summary, "metrics": f.metrics} for f in s.query(Flag).filter(Flag.family == "DP").order_by(Flag.strength.desc()).limit(100)]
    return {"titles": n, "by_country": [{"country": c, "titles": k} for c, k in by_country], "flags": flags}


# ---------------------------------------------------------------- W2 Claim vs Plume
@router.get("/tools/plumes")
def plumes_page():
    return wpage("plumes.html")


@router.get("/api/plumes")
def plumes_data(s=Depends(get_session)):
    from collections import defaultdict
    from core.models import Plume
    from engines import plumes as pl
    src = defaultdict(list)
    for p in s.query(Plume).filter(Plume.source_id.isnot(None)):
        src[p.source_id].append(p)
    sources = []
    for sid, ps in src.items():
        sources.append({"id": sid, "lat": round(sum(p.lat for p in ps) / len(ps), 4), "lon": round(sum(p.lon for p in ps) / len(ps), 4), "plumes": len(ps),
                        "days": len({p.at.date() for p in ps}), "max_kg_h": round(max((p.rate_kg_h or 0) for p in ps)), "gas": ps[0].gas,
                        "operator": ps[0].operator, "last": str(max(p.at for p in ps).date())})
    return {"sources": sorted(sources, key=lambda x: -x["max_kg_h"])[:1500], "cp01": pl.leaks_vs_claims(s)[:50]}


# ---------------------------------------------------------------- W8 Double Dip
@router.get("/tools/double-dip")
def doubledip_page():
    return wpage("doubledip.html")


@router.get("/api/doubledip")
def doubledip_data(country: str = "MD", s=Depends(get_session)):
    from engines import doubledip as dd
    return {"country": country.upper(), "pairs": dd.candidates(s, country.upper()[:2], min_sim=0.5)[:100]}


# ---------------------------------------------------------------- M7 Risk Forecast
@router.get("/tools/risk")
def risk_page():
    return wpage("risk.html")


@router.get("/api/risk")
def risk_data(s=Depends(get_session)):
    import json
    from core import config
    from core.models import RiskForecast
    from pathlib import Path
    p = Path(config.DATA_DIR) / "risk" / "walk_forward.json"
    rows = [{"buyer": r.buyer, "country": r.country, "city": r.city, "lat": r.lat, "lon": r.lon, "level": r.level, "predicted": round(r.predicted, 3),
             "month": str(r.month), "reasons": r.reasons, "model": r.model} for r in s.query(RiskForecast).order_by(RiskForecast.predicted.desc()).limit(600)]
    return {"rows": rows, "validation": json.loads(p.read_text()) if p.exists() else None}


# ---------------------------------------------------------------- M8 Citizen Check
from fastapi import File, Form, Header, UploadFile  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402
from products.shield.common import RateLimit  # noqa: E402

_citizen_rl = RateLimit(per_minute=10)


class JoinIn(BaseModel):
    handle: str = Field(default="contributor", max_length=40)
    lat: float
    lon: float
    radius_km: int = Field(default=5, ge=1, le=25)
    consent: bool


@router.get("/tools/citizen-check")
def citizen_page():
    return wpage("citizen.html")


@router.post("/api/citizen/join")
def citizen_join(body: JoinIn, s=Depends(get_session), _=Depends(_citizen_rl)):
    from engines import citizen
    if not body.consent:
        raise HTTPException(400, "Please accept the rules first")
    try:
        u, tok = citizen.join(s, body.handle, body.lat, body.lon, body.radius_km)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    s.commit()
    return {"token": tok, "handle": u.handle, "area": [u.area_lat, u.area_lon], "note": "Keep this code: it is shown once and is your login."}


def _user(s, token):
    from engines import citizen
    u = citizen.user_by_token(s, token)
    if not u:
        raise HTTPException(401, "unknown code")
    return u


@router.get("/api/citizen/me")
def citizen_me(x_citizen_token: str = Header(default=""), s=Depends(get_session)):
    from engines import citizen
    u = _user(s, x_citizen_token)
    ts = citizen.tasks_near(s, u)
    return {"handle": u.handle, "points": u.points, "reputation": citizen.reputation(u), "accepted": u.accepted, "rejected": u.rejected,
            "tasks": [{"id": t.id, "name": t.name, "lat": round(t.lat, 5), "lon": round(t.lon, 5), "status": t.status} for t in ts[:50]]}


@router.post("/api/citizen/tasks/{tid}/photo")
async def citizen_photo(tid: int, file: UploadFile = File(...), label: str = Form(...), x_citizen_token: str = Header(default=""),
                        s=Depends(get_session), _=Depends(_citizen_rl)):
    from fastapi.concurrency import run_in_threadpool
    from core.models import CitizenTask
    from engines import citizen
    u = _user(s, x_citizen_token)
    t = s.get(CitizenTask, tid)
    if not t or t.status != "open":
        raise HTTPException(404, "task not open")
    data = await file.read(25_000_001)
    if len(data) > 25_000_000:
        raise HTTPException(413, "photo too large (max 25 MB)")
    try:
        ph = await run_in_threadpool(citizen.submit, s, u, t, data, label)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    s.commit()
    return {"accepted": ph.accepted, "reasons": ph.reasons, "task_status": t.status, "points": u.points,
            "checks": {k: v for k, v in (ph.checks or {}).items() if k in ("distance_m", "geotruth", "blurred_regions")}}


@router.get("/api/citizen/tasks")
def citizen_tasks(s=Depends(get_session)):
    """Public overview: verified labels only (no photos of people, no contributor names)."""
    from core.models import CitizenTask
    return {"tasks": [{"id": t.id, "name": t.name, "lat": round(t.lat, 4), "lon": round(t.lon, 4), "status": t.status, "label": t.label}
                      for t in s.query(CitizenTask).order_by(CitizenTask.id.desc()).limit(500)]}
