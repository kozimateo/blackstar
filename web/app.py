"""One FastAPI app for the whole suite. Each product adds a router; Caddy serves it on ${DOMAIN}."""
import importlib
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text

from core import review as rv
from core.models import Case, Entity, Flag, MatchCandidate, SourceDocument, SourceHealth
from core.resolve import decide_candidate
from web.auth import current_reviewer
from web.deps import get_session

WEB = Path(__file__).parent
app = FastAPI(title="Suite", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")
app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
# Tool hub: the editor from dev-portfolio-template (MIT, Pavan Joshi), configured for Black Star. It expects a few files at the site root.
app.mount("/hub", StaticFiles(directory=WEB / "hub" / "site", html=True), name="hub")
app.mount("/intros", StaticFiles(directory=WEB / "hub" / "intros"), name="hub-intros")
app.mount("/assets", StaticFiles(directory=WEB / "hub" / "assets"), name="hub-assets")


@app.get("/themes.json", include_in_schema=False)
def hub_themes():
    return FileResponse(WEB / "hub" / "themes.json", media_type="application/json")


@app.get("/github-snapshot.json", include_in_schema=False)
def hub_snapshot():
    return FileResponse(WEB / "hub" / "github-snapshot.json", media_type="application/json")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(WEB / "static" / "favicon.ico", media_type="image/x-icon")


@app.get("/apple-touch-icon.png", include_in_schema=False)
def apple_touch_icon():
    return FileResponse(WEB / "static" / "apple-touch-icon.png", media_type="image/png")


# Product routers register themselves here as they are built (Phase 1+).
for mod in ("products.shield.linkcheck.api", "products.shield.scamradar.api", "products.shield.moneyfinder.api",
            "products.shield.privacy.api", "products.shield.company.api", "products.integrity.api", "products.power.api",
            "products.place.api", "products.sky.api", "products.street.api", "products.watch.api", "products.watchdog.api", "products.property.api", "products.osint.api"):
    try:
        app.include_router(importlib.import_module(mod).router)
    except ModuleNotFoundError as e:
        if not str(e.name or "").startswith("products"):
            raise


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Content-Security-Policy",
                            "default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; "
                            "script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; "
                            "base-uri 'none'; form-action 'self'")
    resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(self)")
    if request.url.path.startswith("/api/") or request.url.path.startswith("/archive/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


def page(name):
    return HTMLResponse((WEB / "pages" / name).read_text())


@app.get("/health")
def health(s=Depends(get_session)):
    try:
        s.execute(text("select 1"))
    except Exception:  # noqa: BLE001
        return JSONResponse({"ok": False, "db": "down"}, status_code=503)
    sources = {h.source: h.status for h in s.query(SourceHealth)}
    return {"ok": True, "db": "ok", "sources": sources, "failing": [k for k, v in sources.items() if v != "ok"]}


# ---------------- review queue ----------------
@app.get("/review", response_class=HTMLResponse)
def review_page():
    return page("review.html")


@app.get("/review/case/{case_id}", response_class=HTMLResponse)
def case_page(case_id: int):
    return page("case.html")


@app.get("/api/review/queue")
def api_queue(status: str = "new,reviewing,need_data", limit: int = 100, s=Depends(get_session),
              me=Depends(current_reviewer)):
    if me.role == "journalist":
        raise HTTPException(403, "journalists use the lead queue (/leads)")
    cases = rv.queue(s, limit=min(limit, 500), status=tuple(status.split(",")))
    return [{"id": c.id, "score": c.score, "tier": c.tier, "status": c.status, "families": c.families,
             "value_eur": c.value_eur, "priority": c.priority, "summary": c.summary, "names_person": c.names_person}
            for c in cases]


@app.get("/api/review/case/{case_id}")
def api_case(case_id: int, s=Depends(get_session), me=Depends(current_reviewer)):
    c = s.get(Case, case_id)
    if not c or (me.role == "journalist" and c.status not in ("confirmed", "published")):
        raise HTTPException(404)
    flags = s.query(Flag).filter(Flag.id.in_(c.flag_ids or [])).all()
    ents = s.query(Entity).filter(Entity.cluster_id.in_(c.entity_ids or [])).all()
    doc_ids = {d for f in flags for d in (f.evidence_doc_ids or [])}
    docs = s.query(SourceDocument).filter(SourceDocument.id.in_(doc_ids)).all() if doc_ids else []
    from core.models import ReviewAction
    acts = s.query(ReviewAction).filter_by(case_id=case_id).order_by(ReviewAction.at).all()
    return {
        "case": {"id": c.id, "score": c.score, "tier": c.tier, "status": c.status, "families": c.families,
                 "value_eur": c.value_eur, "summary": c.summary, "names_person": c.names_person,
                 "notes": c.reviewer_notes},
        "flags": [{"id": f.id, "detector": f.detector_id, "version": f.detector_version, "family": f.family,
                   "strength": f.strength, "summary": f.summary, "metrics": f.metrics, "baseline": f.baseline,
                   "innocent_reasons": f.innocent_reasons, "evidence": f.evidence_doc_ids, "date": f.event_date}
                  for f in flags],
        "entities": [{"id": e.id, "cluster": e.cluster_id, "kind": e.kind, "name": e.canonical_name,
                      "country": e.country} for e in ents],
        "documents": [{"id": d.id, "url": d.url, "sha256": d.sha256, "fetched_at": d.fetched_at} for d in docs],
        "actions": [{"reviewer": a.reviewer, "action": a.action, "reason": a.reason_code, "note": a.note, "at": a.at}
                    for a in acts],
    }


class ActionIn(BaseModel):
    action: str
    reason_code: str | None = None
    note: str | None = None


@app.post("/api/review/case/{case_id}/action")
def api_action(case_id: int, body: ActionIn, s=Depends(get_session), me=Depends(current_reviewer)):
    if me.role == "journalist":
        raise HTTPException(403, "journalists can read and claim leads, not change verdicts")
    try:
        c = rv.act(s, case_id, me.name, body.action, body.reason_code, body.note)
    except rv.ReviewError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True, "status": c.status}


@app.get("/api/review/matches")
def api_matches(s=Depends(get_session), me=Depends(current_reviewer)):
    out = []
    for m in s.query(MatchCandidate).filter_by(status="pending").order_by(MatchCandidate.probability.desc()).limit(200):
        a, b = s.get(Entity, m.a_id), s.get(Entity, m.b_id)
        out.append({"id": m.id, "p": m.probability, "features": m.features,
                    "a": {"id": a.id, "name": a.canonical_name, "kind": a.kind, "country": a.country},
                    "b": {"id": b.id, "name": b.canonical_name, "kind": b.kind, "country": b.country}})
    return out


class MatchIn(BaseModel):
    accept: bool


@app.post("/api/review/matches/{cand_id}")
def api_match_decide(cand_id: int, body: MatchIn, s=Depends(get_session), me=Depends(current_reviewer)):
    decide_candidate(s, cand_id, body.accept, me.name)
    return {"ok": True}


@app.get("/archive/{doc_id}")
def archived(doc_id: int, s=Depends(get_session), me=Depends(current_reviewer)):
    d = s.get(SourceDocument, doc_id)
    if not d or not d.archive_path or not Path(d.archive_path).is_file():
        raise HTTPException(404)
    return FileResponse(d.archive_path, media_type=d.content_type or "application/octet-stream",
                        headers={"Content-Disposition": "attachment"})


class LoginIn(BaseModel):
    token: str


@app.post("/api/login")
def api_login(body: LoginIn, request: Request, s=Depends(get_session)):
    from core.models import Reviewer
    from web.auth import hash_token
    r = s.query(Reviewer).filter_by(token_hash=hash_token(body.token.strip()), active=True).first()
    if not r:
        raise HTTPException(401, "invalid token")
    resp = JSONResponse({"ok": True, "name": r.name})
    resp.set_cookie("suite_token", body.token.strip(), httponly=True, samesite="strict",
                    secure=request.url.scheme == "https", max_age=30 * 86400)
    return resp
