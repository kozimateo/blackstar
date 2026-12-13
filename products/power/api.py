"""Power Map pages. Until POWER_PUBLIC=1 (set only after the EU lawyer check), every page and API here needs a
reviewer login. Relatives' names need two reviewer approvals before any page shows them."""
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Cookie
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from core import config
from core.models import CorrectionRequest
from engines.power import circle as m11
from engines.power import profile
from products.shield.common import RateLimit, page
from web.auth import current_reviewer
from web.deps import get_session

router = APIRouter()
limit = RateLimit(per_minute=30)
form_limit = RateLimit(per_minute=3)


def public():
    return config.get("POWER_PUBLIC", "0") == "1"


def gate(authorization: str | None = Header(default=None), suite_token: str | None = Cookie(default=None), s=Depends(get_session)):
    if public():
        return None
    return current_reviewer(authorization=authorization, suite_token=suite_token, s=s)


@router.get("/api/power/search")
async def api_search(q: str = Query(min_length=2, max_length=120), s=Depends(get_session), _=Depends(limit), who=Depends(gate)):
    return await run_in_threadpool(profile.search, s, q)


@router.get("/api/power/person/{cluster_id}")
async def api_person(cluster_id: int, s=Depends(get_session), _=Depends(limit), who=Depends(gate)):
    p = await run_in_threadpool(profile.person_profile, s, cluster_id, False)
    if not p:
        raise HTTPException(404, "Person not found")
    return p


@router.post("/api/power/relative/{relation_id}/approve")
async def api_approve(relation_id: int, s=Depends(get_session), who=Depends(current_reviewer)):
    try:
        shown = await run_in_threadpool(m11.approve, s, relation_id, who.name)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    s.commit()
    return {"revealed": shown}


class Correction(BaseModel):
    kind: str = Field(pattern="^(correction|reply)$")
    subject: int | None = None
    section: str | None = Field(default=None, max_length=40)
    message: str = Field(min_length=10, max_length=5000)
    contact: str | None = Field(default=None, max_length=200)


@router.post("/api/power/correction")
async def api_correction(c: Correction, s=Depends(get_session), _=Depends(form_limit)):
    s.add(CorrectionRequest(kind=c.kind, subject_cluster=c.subject, section=c.section, message=c.message.strip(),
                            contact=(c.contact or "").strip() or None))
    s.commit()
    return {"ok": True, "detail": "Thank you. A reviewer reads every message; accepted corrections and replies are published next to the item."}


@router.get("/power")
def power_page():
    return page("power.html", root="/power")


@router.get("/power/person/{cluster_id}")
def power_person_page(cluster_id: int):
    return page("power.html", root="/power")
