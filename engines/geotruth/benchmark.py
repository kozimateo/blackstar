"""Geo-Truth benchmark: 20 claims about 10 Wikimedia Commons photos (CC licences, credited in the JSON).
Real = the place and time recorded for the photo; fake = the same photo re-captioned with another place, time or event.
A case is judged correctly when a real claim is NOT 'contradicted' and a fake claim IS 'contradicted'."""
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path

from core import config
from engines.geotruth.report import check

DATA = Path(__file__).with_name("data") / "benchmark.json"
UA = "suite-geotruth-test/1.0 (research benchmark)"


def _img(url):
    d = Path(config.DATA_DIR) / "geotruth-bench"
    d.mkdir(parents=True, exist_ok=True)
    p = d / (str(abs(hash(url))) + ".jpg")
    if not p.exists():
        from ingest.http import client, get
        for _ in range(5):
            try:
                with client(timeout=60, headers={"User-Agent": UA}) as c:
                    p.write_bytes(get(c, url, max_bytes=10_000_000).content)
                break
            except Exception:  # noqa: BLE001  (Commons rate limits shared IPs)
                time.sleep(30)
    return p.read_bytes()


def run(cases=None):
    cases = cases or json.loads(DATA.read_text())
    out = []
    for c in cases:
        r = check(_img(c["url"]), c["lat"], c["lon"], datetime.fromisoformat(c["when"]), event=c.get("event"))
        ok = (r["verdict"] != "contradicted") if c["truth"] == "real" else (r["verdict"] == "contradicted")
        out.append({"id": c["id"], "truth": c["truth"], "verdict": r["verdict"], "score": r["score"], "correct": ok,
                    "reasons": [x["text"] for x in r["checks"] if x["verdict"] != "neutral"]})
    return out


__all__ = ["subprocess"]
