"""Sky Sweep: look up a star in NASA's public exoplanet archive and check whether a dip you found is already known.
The full hunting program is tools/skysweep/skysweep.py (runs on your own computer or the server, not in a web request)."""
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse

from products.shield.common import PAGES as SHIELD_PAGES
from products.shield.common import RateLimit
from products.sky import engine

router = APIRouter()
PAGES = Path(__file__).parent / "pages"
rl = RateLimit(per_minute=20)
_transport = None  # tests replace this with an httpx.MockTransport


def _run(fn, *a):
    try:
        return fn(*a, _transport)
    except engine.BadQuery as e:
        raise HTTPException(400, str(e)) from e
    except (httpx.HTTPError, RuntimeError, ValueError) as e:
        raise HTTPException(502, "NASA's exoplanet archive isn't answering. Try again in a minute.") from e


@router.get("/tools/sky-sweep")
def sky_page():
    return HTMLResponse((PAGES / "skysweep.html").read_text().replace("{{nav}}", (SHIELD_PAGES / "_nav.html").read_text()))


@router.get("/api/sky/star")
def api_star(q: str = Query(min_length=2, max_length=60), _=Depends(rl)):
    return _run(engine.lookup, q)


@router.get("/api/sky/crosscheck")
def api_crosscheck(tic: int = Query(ge=1, le=999999999999), period: float = Query(), _=Depends(rl)):
    return _run(engine.crosscheck, tic, period)
