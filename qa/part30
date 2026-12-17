"""Money Finder: a link hub to every official US unclaimed-money search. No scraping, no captcha bypass, and the
name the user types never leaves their browser."""
import json
from pathlib import Path

from fastapi import APIRouter

from products.shield.common import page

router = APIRouter()
HERE = Path(__file__).parent
STATES = json.loads((HERE / "states.json").read_text())
SOURCES = json.loads((HERE / "sources.json").read_text())


@router.get("/api/money/sources")
def sources():
    return {"states": STATES, "federal": SOURCES}


@router.get("/tools/money-finder")
def money_page():
    return page("moneyfinder.html")


def check_links(transport=None):
    """Re-test every link (monthly timer). Returns list of (name, url, problem)."""
    from core import netsafe
    bad = []
    for item in [*({"name": s["name"], "url": s["url"]} for s in STATES), *SOURCES]:
        try:
            r = netsafe.fetch(item["url"], max_bytes=200_000, timeout=20, transport=transport)
            if r.status is None or r.status >= 400:
                bad.append((item["name"], item["url"], r.error or f"HTTP {r.status}"))
        except netsafe.BlockedURL as e:
            bad.append((item["name"], item["url"], str(e)))
    return bad
