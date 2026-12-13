"""Link Check API and pages. GET/POST /api/check, /r/<id> shared results (7 days)."""
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core import netsafe
from core.models import LinkShare, now
from engines.linkcheck.checks import check
from products.shield.common import RateLimit, page
from web.deps import get_session

router = APIRouter()
limit = RateLimit(per_minute=20)
KEEP_DAYS = 7


async def _run(url):
    try:
        return await run_in_threadpool(check, url)
    except netsafe.BlockedURL:
        raise HTTPException(400, "This link points to a private or internal address, so we won't open it.") from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


class CheckIn(BaseModel):
    url: str
    share: bool = False


@router.get("/api/check")
async def api_check_get(url: str, _=Depends(limit)):
    return await _run(url)


@router.post("/api/check")
async def api_check(body: CheckIn, s=Depends(get_session), _=Depends(limit)):
    res = await _run(body.url)
    if body.share:
        res["share_id"] = _store(s, res)
    return res


def _store(s, res):
    s.query(LinkShare).filter(LinkShare.created_at < now() - timedelta(days=KEEP_DAYS)).delete()
    sid = secrets.token_urlsafe(9)
    s.add(LinkShare(id=sid, result=res))
    s.commit()
    return sid


@router.get("/api/r/{sid}")
def api_shared(sid: str, s=Depends(get_session)):
    row = s.get(LinkShare, sid)
    if not row or row.created_at < now() - timedelta(days=KEEP_DAYS):
        raise HTTPException(404, "This result has expired (results are kept 7 days).")
    return row.result


@router.get("/tools/link-check")
def link_page():
    return page("linkcheck.html")


@router.get("/r/{sid}")
def shared_page(sid: str):
    return page("linkcheck.html")


@router.get("/tools")
def tools_home():
    return page("tools.html")
