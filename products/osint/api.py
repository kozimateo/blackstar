"""Phase 8: OSINT toolkit (O1 Infra X-ray, O3 Media Ownership, O4 Court & Gazette Watch, O5 Crypto Trail, O8 Image &
Video Lab, O9 Place Time Machine), the front door (O10 Unified Search + Graph) and the public site with the journalist
lead queue. Look-ups made by visitors are not logged or stored."""
from datetime import datetime
from pathlib import Path

from fastapi import Request, APIRouter, Cookie, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from products.shield.common import PAGES as SHIELD_PAGES
from products.shield.common import RateLimit
from web.auth import current_reviewer, hash_token
from web.deps import get_session

router = APIRouter()
PAGES = Path(__file__).parent / "pages"
lookups = RateLimit(per_minute=20)
heavy = RateLimit(per_minute=6)            # live infra look-ups
wallet_rl = RateLimit(per_minute=8)        # live blockchain look-ups
image_rl = RateLimit(per_minute=6)         # Image Lab uploads
scene_rl = RateLimit(per_minute=30)        # new satellite crops (cached crops are free)


def opage(name):
    return HTMLResponse((PAGES / name).read_text().replace("{{nav}}", (SHIELD_PAGES / "_nav.html").read_text()))


def viewer(authorization: str | None = Header(default=None), suite_token: str | None = Cookie(default=None), s=Depends(get_session)):
    """'reviewer' / 'journalist' / 'admin' for logged-in accounts, else 'public'. Never fails."""
    from core.models import Reviewer
    tok = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else suite_token
    if not tok:
        return "public"
    r = s.query(Reviewer).filter_by(token_hash=hash_token(tok), active=True).first()
    return r.role if r else "public"


PERSON_HIDDEN = "a person (named for reviewers)"


# ---------------------------------------------------------------- O10 front door
@router.get("/")
def home():
    return opage("home.html")


@router.get("/search")
def search_page():
    return opage("search.html")


@router.get("/api/search")
def api_search(q: str, s=Depends(get_session), who=Depends(viewer), _=Depends(lookups)):
    from engines import search
    return search.search(s, q, viewer=who)


@router.get("/api/graph/explain")
def api_explain(a: int, b: int, s=Depends(get_session), who=Depends(viewer)):
    from engines import search
    return {"paths": search.explain(s, a, b, viewer=who)}


@router.get("/api/graph/{entity_id}")
def api_graph(entity_id: int, s=Depends(get_session), who=Depends(viewer)):
    from engines import search
    g = search.graph(s, entity_id, viewer=who)
    if g is None:
        raise HTTPException(404, "not found")
    return g


# ---------------------------------------------------------------- O1 Infra X-ray
@router.get("/tools/infra")
def infra_page():
    return opage("infra.html")


@router.get("/api/infra")
async def api_infra(domain: str, s=Depends(get_session), _=Depends(heavy)):
    from core import netsafe
    from engines import infra
    try:
        r = await run_in_threadpool(infra.xray, s, domain)
    except (ValueError, netsafe.BlockedURL) as e:
        raise HTTPException(400, str(e)) from None
    if r is None:
        raise HTTPException(404, "no data")
    return r


@router.get("/api/infra/clusters")
def api_infra_clusters(s=Depends(get_session)):
    from engines import infra
    return {"clusters": [{k: v for k, v in c.items() if k != "links"} | {"links": c["links"][:50]} for c in infra.clusters(s)[:60]],
            "innocent_reasons": infra.INNOCENT}


class CrawlIn(BaseModel):
    domains: list[str] = Field(max_length=200)
    source: str = Field(default="investigation", max_length=40)


@router.post("/api/infra/crawl")
async def api_infra_crawl(body: CrawlIn, s=Depends(get_session), me=Depends(current_reviewer)):
    from engines import infra
    done = []
    for d in body.domains:
        try:
            snap = await run_in_threadpool(infra.snapshot, s, d, None, body.source)
            done.append(snap.domain)
        except Exception as e:  # noqa: BLE001
            done.append(f"{d}: {type(e).__name__}")
    s.commit()
    return {"crawled": done}


# ---------------------------------------------------------------- O3 Media Ownership
@router.get("/tools/media")
def media_page():
    return opage("media.html")


@router.get("/api/media/outlets")
def api_media_outlets(country: str | None = None, s=Depends(get_session), who=Depends(viewer)):
    from engines import media
    from engines.search import _people_public
    rows = media.outlets(s, country.upper()[:2] if country else None)
    if who == "public" and not _people_public():  # owners who are people: named for reviewers until the legal review
        for r in rows:
            r["owners"] = [PERSON_HIDDEN if k == "person" else n for n, k in zip(r["owners"], r["owner_kinds"])]
    return {"outlets": rows}


@router.get("/api/media/outlet/{eid}")
def api_media_outlet(eid: int, s=Depends(get_session), who=Depends(viewer)):
    from core.models import Entity
    from engines import media
    from engines.search import _people_public
    e = s.get(Entity, eid)
    if not e or not (e.attrs or {}).get("media"):
        raise HTTPException(404, "not an outlet")
    r = media.outlet_report(s, e)
    if who == "public" and not _people_public():
        r["links_to_officials"] = [{"count_only": True}] * len(r["links_to_officials"])
        for chain in r.get("owners") or []:
            for o in chain:
                if o.get("kind") == "person":
                    o["name"], o["id"] = PERSON_HIDDEN, None
    return r


# ---------------------------------------------------------------- O4 Court & Gazette Watch
@router.get("/tools/courts")
def courts_page():
    return opage("courts.html")


@router.get("/api/gazette")
def api_gazette(matched: bool = False, s=Depends(get_session)):
    from engines import gazette
    return {"notices": gazette.recent(s, matched_only=matched)}


# ---------------------------------------------------------------- O5 Crypto Trail
@router.get("/tools/crypto")
def crypto_page():
    return opage("crypto.html")


@router.get("/api/crypto/check")
async def api_crypto_check(address: str, s=Depends(get_session), _=Depends(wallet_rl)):
    from engines import crypto
    if not crypto.chain_of(address):
        raise HTTPException(400, "Enter a Bitcoin or Ethereum address.")
    return await run_in_threadpool(crypto.exposure, s, address)


@router.get("/api/crypto/watched")
def api_crypto_watched(s=Depends(get_session)):
    from sqlalchemy import func
    from core.models import CryptoAddress
    rows = s.query(CryptoAddress).filter(CryptoAddress.category == "watched").all()
    counts = dict(s.query(CryptoAddress.category, func.count(CryptoAddress.id)).group_by(CryptoAddress.category).all())
    return {"counts": counts, "watched": [{"address": r.address, "label": r.label, "source_url": r.source_url, "checked": str(r.checked_at)[:16] if r.checked_at else None,
                                           "paths_in": len([p for p in (r.exposure or {}).get("paths", []) if p["steps"][0]["direction"] == "in"])} for r in rows]}


class WatchIn(BaseModel):
    address: str
    label: str = Field(max_length=300)
    source_url: str
    entity_id: int | None = None


@router.post("/api/crypto/watch")
def api_crypto_watch(body: WatchIn, s=Depends(get_session), me=Depends(current_reviewer)):
    from engines import crypto
    if me.role == "journalist":
        raise HTTPException(403, "reviewers add watched addresses")
    try:
        r = crypto.add_watched(s, body.address, body.label, body.source_url, body.entity_id)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    s.commit()
    return {"ok": True, "address": r.address}


# ---------------------------------------------------------------- O8 Image & Video Lab
@router.get("/tools/image-lab")
def imagelab_page():
    return opage("imagelab.html")


@router.post("/api/imagelab")
async def api_imagelab(file: UploadFile = File(...), lat: float | None = Form(None), lon: float | None = Form(None), when: str | None = Form(None),
                       s=Depends(get_session), _=Depends(image_rl)):
    from engines import imagelab
    data = await file.read(60_000_001)
    if len(data) > 60_000_000:
        raise HTTPException(413, "file too large (max 60 MB)")
    w = None
    if when:
        try:
            w = datetime.fromisoformat(when)
        except ValueError:
            raise HTTPException(400, "time must look like 2026-05-01T14:30+03:00") from None
    try:
        return await run_in_threadpool(imagelab.analyse, s, data, file.filename or "", lat, lon, w)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


# ---------------------------------------------------------------- O9 Place Time Machine
@router.get("/tools/place")
def place_page():
    return opage("place.html")


def _ll(lat, lon):
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise HTTPException(400, "bad coordinates")


@router.get("/api/place")
def api_place(lat: float, lon: float, s=Depends(get_session), _=Depends(lookups)):
    from engines import placetm
    _ll(lat, lon)
    return placetm.everything(s, lat, lon)


@router.get("/api/place/history")
async def api_place_history(lat: float, lon: float, _=Depends(lookups)):
    from engines import placetm
    _ll(lat, lon)
    try:
        return {"scenes": await run_in_threadpool(placetm.history, lat, lon)}
    except IOError as e:
        raise HTTPException(502, str(e)) from None


@router.get("/api/place/scene")
async def api_place_scene(request: Request, lat: float, lon: float, id: str):
    from engines import placetm
    _ll(lat, lon)
    if not id.replace("_", "").replace("-", "").isalnum() or len(id) > 60:
        raise HTTPException(400, "bad scene id")
    hit = placetm.cached(round(lat, 4), round(lon, 4), id)
    if hit:
        return Response(hit, media_type="image/png", headers={"Cache-Control": "public, max-age=604800"})
    scene_rl(request)
    try:
        png = await run_in_threadpool(placetm.crop, round(lat, 4), round(lon, 4), id)
    except (ValueError, IOError) as e:
        raise HTTPException(404, str(e)) from None
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=604800"})


# ---------------------------------------------------------------- public site
@router.get("/cases")
def cases_page():
    return opage("cases.html")


@router.get("/cases/{cid}")
def case_public_page(cid: int):
    return opage("case_public.html")


@router.get("/methods")
def methods_page():
    return opage("methods.html")


@router.get("/corrections")
def corrections_page():
    return opage("corrections.html")


@router.get("/api/public/stats")
def api_public_stats(s=Depends(get_session)):
    from engines import publicsite
    return publicsite.stats(s)


@router.get("/api/public/cases")
def api_public_cases(s=Depends(get_session)):
    from engines import publicsite
    return {"cases": publicsite.published(s)}


@router.get("/api/public/cases/{cid}")
def api_public_case(cid: int, s=Depends(get_session)):
    from engines import publicsite
    c = publicsite.case_public(s, cid)
    if not c:
        raise HTTPException(404, "not published")
    return c


@router.get("/api/public/methods")
def api_public_methods():
    from engines import publicsite
    return {"areas": publicsite.methods()}


form_limit = RateLimit(per_minute=4)


class CorrectionIn(BaseModel):
    kind: str = Field(pattern="^(correction|reply)$")
    case_id: int | None = None
    section: str | None = Field(default=None, max_length=40)
    message: str = Field(min_length=10, max_length=5000)
    contact: str | None = Field(default=None, max_length=200)


@router.post("/api/public/correction")
def api_public_correction(body: CorrectionIn, s=Depends(get_session), _=Depends(form_limit)):
    from core.models import Case, CorrectionRequest
    cluster = None
    if body.case_id:
        c = s.get(Case, body.case_id)
        cluster = (c.entity_ids or [None])[0] if c else None
    s.add(CorrectionRequest(kind=body.kind, subject_cluster=cluster, section=(body.section or (f"case {body.case_id}" if body.case_id else None)),
                            message=body.message.strip(), contact=(body.contact or "").strip() or None))
    s.commit()
    return {"ok": True, "detail": "Thank you. A reviewer reads every message; accepted corrections and replies are published next to the case."}


# ---------------------------------------------------------------- journalist lead queue
@router.get("/leads")
def leads_page():
    return opage("leads.html")


def _journalist(me=Depends(current_reviewer)):
    if me.role not in ("journalist", "admin", "reviewer"):
        raise HTTPException(403, "journalist account needed")
    return me


@router.get("/api/leads")
def api_leads(s=Depends(get_session), me=Depends(_journalist)):
    from engines import publicsite
    return {"me": me.name, "role": me.role, "leads": publicsite.leads(s)}


class ClaimIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


@router.post("/api/leads/{cid}/claim")
def api_lead_claim(cid: int, body: ClaimIn, s=Depends(get_session), me=Depends(_journalist)):
    from engines import publicsite
    try:
        publicsite.claim(s, cid, me.name, body.note)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    s.commit()
    return {"ok": True}
