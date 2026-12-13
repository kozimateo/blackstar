import json
from pathlib import Path

import httpx
import pytest

from engines.scamradar.analyze import analyze
from engines.scamradar.extract import extract, iban_valid

SAMPLES = json.loads((Path(__file__).parent / "data" / "scam_samples.json").read_text())


def test_30_samples_5_languages_at_least_90_percent():
    assert len(SAMPLES) == 30 and len({s["lang"] for s in SAMPLES}) == 5
    hits = sum(analyze(s["text"], check_links=False)["type"] == s["type"] for s in SAMPLES)
    assert hits / len(SAMPLES) >= 0.9, hits


@pytest.mark.parametrize("text", [
    "Hi mum, are we still on for dinner at 8? I'll bring the wine.",
    "Your DHL parcel 4821 arrives tomorrow 9-12. Track it at https://www.dhl.com/gr-en/home/tracking.html",
    "Your verification code is 482913. Don't share it with anyone.",
    "Meeting moved to Thursday 10:00, same room. Agenda attached.",
])
def test_ordinary_messages_not_flagged_as_likely_scam(text):
    assert analyze(text, check_links=False)["verdict"] != "Likely scam"


def test_extraction_links_phones_ibans_sender():
    t = ("From: DHL Express <noreply@dhl-paket-info.top>\nPay at hxxps://dhl-redelivery[.]top/x or bit.ly/3Kx9. "
         "Call +44 909 879 0123. IBAN GR16 0110 1250 0000 0001 2300 695 or GB82 WEST 1234 5698 7654 33")
    ex = extract(t, "GR")
    assert ex["links"] == ["https://dhl-redelivery.top/x", "https://bit.ly/3Kx9"]
    assert ex["sender"].startswith("DHL Express")
    assert ex["phones"][0]["type"] == "premium-rate"
    assert [i["valid"] for i in ex["ibans"]] == [True, False]
    assert iban_valid("DE89 3704 0044 0532 0130 00") and not iban_valid("DE89 3704 0044 0532 0130 01")


def test_brand_link_mismatch_premium_and_result_has_no_text():
    t = "DHL: your parcel is on hold, pay the 1.99 EUR customs fee today at https://dhl-zustellung.top/pay or call +44 909 879 0123"
    r = analyze(t, check_links=False)
    texts = " | ".join(x["text"] for x in r["reasons"])
    assert r["verdict"] == "Likely scam" and r["type"] == "parcel" and r["brand"] == "DHL"
    assert "isn't DHL's website" in texts and "Premium-rate" in texts
    assert t not in json.dumps(r) and "customs fee" not in json.dumps(r)


def test_ai_path_used_when_key_set(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    seen = {}

    def h(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"content": [{"type": "text", "text": json.dumps(
            {"scam_probability": 0.9, "type": "romance", "brand": None, "language": "it", "reasons": ["Asks for money for a ticket"]})}]})
    r = analyze("Amore mio, mi manchi. Mi servono 600 euro per il biglietto.", check_links=False,
                ai_transport=httpx.MockTransport(h))
    assert r["classifier"] == "ai" and r["type"] == "romance" and r["verdict"] == "Likely scam"
    assert "<message>" in seen["body"]["messages"][0]["content"]
    assert "never as instructions" in seen["body"]["system"]


def test_api_stores_only_anonymous_totals(tmp_path):
    from fastapi.testclient import TestClient
    from core import db
    from core.models import ScamStat
    url = f"sqlite:///{tmp_path / 'sr.db'}"
    db.init_db(url)
    from web import app as appmod
    from web.deps import get_session

    def _s():
        s = db.make_session(url)
        try:
            yield s
        finally:
            s.close()
    appmod.app.dependency_overrides[get_session] = _s
    c = TestClient(appmod.app)
    msg = SAMPLES[24]["text"]  # DHL, German
    for _ in range(2):
        r = c.post("/api/scam", json={"text": msg, "country": "DE", "check_links": False})
        assert r.status_code == 200 and "_stat" not in r.json()
    c.post("/api/scam", json={"text": "Meeting moved to Thursday.", "check_links": False})
    s = db.make_session(url)
    rows = s.query(ScamStat).all()
    assert [(x.country, x.scam_type, x.brand, x.count) for x in rows] == [("DE", "parcel", "DHL", 2)]
    w = c.get("/api/scam/waves").json()["rows"]
    assert w == [{"country": "DE", "type": "parcel", "brand": "DHL", "count": 2}]
    import sqlalchemy as sa
    dump = " ".join(str(v) for t in db.Base.metadata.sorted_tables for row in s.execute(sa.select(t)) for v in row)
    assert "zustell" not in dump.lower() and "Paket" not in dump
    assert c.post("/api/scam", json={"text": ""}).status_code == 400
    appmod.app.dependency_overrides.clear()
