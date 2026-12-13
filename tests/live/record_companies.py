"""Re-record the fixtures for tests/test_company_resolution.py from the live SEC and GLEIF APIs.
python tests/live/record_companies.py   (needs network; SEC_USER_AGENT optional)"""
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

OUT = Path(__file__).resolve().parents[1] / "data" / "companies" / "fixtures.json"
UA = {"User-Agent": "Suite research fixtures admin@example.org"}
TICKERS = ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "TSLA", "NVDA", "JPM", "JNJ", "WMT", "PG", "KO", "PEP", "F", "GM",
           "GIS", "DAL", "INTC", "CSCO", "ORCL"]
DECOYS = ["APLE", "JCI", "DLA"]  # similar names: Apple Hospitality REIT, Johnson Controls, Delta Apparel
EXTRA_GLEIF = ["Ford Motor Credit Company LLC"]
# official legal names as GLEIF spells them (SEC uses short forms like "MICROSOFT CORP")
LEGAL = {"MSFT": "Microsoft Corporation", "AMZN": "Amazon.com, Inc.", "NVDA": "NVIDIA Corporation",
         "PG": "The Procter & Gamble Company", "F": "Ford Motor Company", "KO": "The Coca-Cola Company",
         "GM": "General Motors Company", "INTC": "Intel Corporation", "ORCL": "Oracle Corporation",
         "JCI": "Johnson Controls International plc", "WMT": "Walmart Inc.", "CSCO": "Cisco Systems, Inc."}


def main():
    fx = {}
    c = httpx.Client(headers=UA, timeout=30, follow_redirects=True)
    tick = {v["ticker"].upper(): v for v in c.get("https://www.sec.gov/files/company_tickers.json").json().values()}
    names = []
    for t in TICKERS + DECOYS:
        if t not in tick:
            print("missing ticker", t, file=sys.stderr)
            continue
        cik = int(tick[t]["cik_str"])
        url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
        j = c.get(url).json()
        j["filings"] = {"recent": {"filingDate": j.get("filings", {}).get("recent", {}).get("filingDate", [])[:1]}}
        fx[url] = j
        names.append((t, j["name"]))
        time.sleep(0.2)
    for t, name in names + [("", n) for n in EXTRA_GLEIF]:
        url = "https://api.gleif.org/api/v1/lei-records"
        if t in LEGAL:
            r = c.get(url, params={"filter[entity.legalName]": LEGAL[t], "page[size]": 3}).json()
            recs = [d for d in r.get("data", []) if d["attributes"]["entity"]["status"] == "ACTIVE"][:1]
            if recs:
                fx[f"gleif:{name}"] = recs[0]
                time.sleep(0.3)
                continue
        params = {"filter[entity.legalName]": name, "page[size]": 3}
        r = c.get(url, params=params).json()
        data = r.get("data") or []
        if not data:
            sys.path.insert(0, str(OUT.parents[2]))
            from core.normalize import name_latin
            want = name_latin(name, "company")
            data = c.get(url, params={"filter[fulltext]": name, "page[size]": 20}).json().get("data", [])
            data = sorted(data, key=lambda d: (name_latin(d["attributes"]["entity"]["legalName"]["name"], "company") != want,
                                               d["attributes"]["entity"]["status"] != "ACTIVE"))
        recs = [d for d in data if d["attributes"]["entity"]["status"] == "ACTIVE"][:1]
        if recs:
            fx[f"gleif:{name}"] = recs[0]
        else:
            print("no gleif for", name, file=sys.stderr)
        time.sleep(0.3)
    OUT.write_text(json.dumps(fx, indent=0))
    print(len(fx), "fixtures ->", OUT)


if __name__ == "__main__":
    main()
