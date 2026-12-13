import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from web.app import app

MF = Path(__file__).resolve().parents[1] / "products" / "shield" / "moneyfinder"


@pytest.mark.parametrize("path,needle", [("/tools", "Free safety tools"), ("/tools/link-check", "Link Check"),
                                         ("/tools/scam-radar", "Scam Radar"), ("/tools/money-finder", "Money Finder"),
                                         ("/tools/privacy-check", "Safety Check")])
def test_pages(path, needle):
    r = TestClient(app).get(path)
    assert r.status_code == 200 and needle in r.text and "{{nav}}" not in r.text


def test_money_finder_has_all_50_states_and_dc():
    states = json.loads((MF / "states.json").read_text())
    codes = {s["code"] for s in states}
    assert len(states) == 51 and len(codes) == 51 and "DC" in codes
    assert all(s["url"].startswith("https://") for s in states)
    fed = json.loads((MF / "sources.json").read_text())
    assert {f["id"] for f in fed} >= {"missingmoney", "irs", "pbgc", "fdic", "ncua", "sec", "treasuryhunt"}
    assert TestClient(app).get("/api/money/sources").json()["states"][0]["code"] == "AL"


def test_money_finder_link_checker_reports_broken(monkeypatch):
    import httpx
    from products.shield.moneyfinder import api
    monkeypatch.setattr("core.netsafe.resolve_public", lambda h, p, r=None: ["93.184.216.34"])
    t = httpx.MockTransport(lambda req: httpx.Response(404 if "claimittexas" in str(req.url) else 200))
    bad = api.check_links(transport=t)
    assert [b[0] for b in bad] == ["Texas"]
