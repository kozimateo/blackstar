"""SEC EDGAR (US listed companies) — free; SEC asks for a User-Agent with contact details (SEC_USER_AGENT in .env)
and max 10 requests/second."""

from core import config
from core.archive import archive_bytes
from core.resolve import upsert_entity
from ingest.http import client, get

TICKERS = "https://www.sec.gov/files/company_tickers.json"
SUB = "https://data.sec.gov/submissions/CIK{cik:010d}.json"


def _ua():
    return config.get("SEC_USER_AGENT") or f"Suite research admin@{config.DOMAIN}"


def ticker_map(transport=None):
    with client(transport, headers={"User-Agent": _ua()}) as c:
        j = get(c, TICKERS).json()
    return {v["ticker"].upper(): (int(v["cik_str"]), v["title"]) for v in j.values()}


def by_cik(session, cik, transport=None):
    url = SUB.format(cik=int(cik))
    with client(transport, headers={"User-Agent": _ua()}) as c:
        r = get(c, url, ok=(200, 404))
    if r.status_code == 404:
        return None
    j = r.json()
    doc = archive_bytes(session, r.content, url=url, source="sec_edgar", content_type="application/json")
    b = (j.get("addresses") or {}).get("business") or {}
    country = "US" if (b.get("stateOrCountry") or "").isalpha() and len(b.get("stateOrCountry") or "") == 2 \
        and not b.get("isForeignLocation") else None
    addr = ", ".join(x for x in (b.get("street1"), b.get("street2"), b.get("city"), b.get("stateOrCountry"), b.get("zipCode")) if x)
    ids = {"cik": str(int(j["cik"]))}
    if j.get("ein") and j["ein"] not in ("000000000",):
        ids["ein"] = j["ein"]
    attrs = {"address": addr or None, "postcode": (b.get("zipCode") or "")[:5] or None, "city": (b.get("city") or "").lower() or None,
             "state": b.get("stateOrCountry"),
             "jurisdiction": f"US-{j['stateOfIncorporation']}" if len(j.get("stateOfIncorporation") or "") == 2
             and (j.get("stateOfIncorporation") or "").isalpha() and country else None,
             "activity_codes": [f"SIC:{j['sic']}"] if j.get("sic") else None,
             "activity": j.get("sicDescription"), "state_of_incorporation": j.get("stateOfIncorporation"),
             "tickers": j.get("tickers") or None, "former_names": [f["name"] for f in j.get("formerNames") or []][:5] or None,
             "website": j.get("website") or None, "phone": j.get("phone") or None,
             "last_filing_date": ((j.get("filings") or {}).get("recent") or {}).get("filingDate", [None])[0]}
    return upsert_entity(session, "company", j["name"], country or "US", ids=ids, attrs=attrs, source_doc_id=doc.id)
