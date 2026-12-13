"""Legal thresholds, fiscal year ends, election dates and public holidays used by the T detectors.
Values are defaults for Greece/EU; override in data/detector_config.json without code changes."""
import json
from datetime import date, timedelta

from core import config

DEFAULTS = {
    # Greek direct-award limit (Law 4412/2016 art. 118 as amended): €30,000 excl. VAT = €37,200 incl. 24% VAT;
    # simplified ("συνοπτικός") tender €60,000 excl. VAT. EU thresholds (2026-27): supplies/services €140,000
    # (central) / €216,000 (sub-central), works €5,404,000. Diavgeia amounts are often VAT-inclusive, so both forms.
    "thresholds": {"GR": [30000, 37200, 60000, 74400, 140000, 216000, 5404000], "CY": [25000, 140000, 216000, 5404000],
                   "*": [140000, 216000, 5404000]},
    "fiscal_year_end": {"GR": "12-31", "CY": "12-31", "*": "12-31"},
    "elections": {"GR": ["2019-07-07", "2023-05-21", "2023-06-25", "2019-05-26", "2023-10-08", "2023-10-15", "2024-06-09",
                         "2027-07-04"],
                  "CY": ["2021-05-30", "2024-06-09", "2026-05-24"]},
    "holidays": {"GR": ["01-01", "01-06", "03-25", "05-01", "08-15", "10-28", "12-25", "12-26"]},
    # minimum days between publication and tender deadline
    "min_tender_days": {"open": 30, "restricted": 25, "accelerated": 15, "simplified": 10, "*": 10},
}


def cfg():
    p = config.DATA_DIR / "detector_config.json"
    if p.exists():
        try:
            return {**DEFAULTS, **json.loads(p.read_text())}
        except ValueError:
            pass
    return DEFAULTS


def thresholds(country):
    c = cfg()["thresholds"]
    return c.get(country or "*", c["*"])


def is_holiday(d, country):
    return d.strftime("%m-%d") in set(cfg()["holidays"].get(country or "", []))


def near_election(d, country, days=60):
    for e in cfg()["elections"].get(country or "", []):
        ed = date.fromisoformat(e)
        if timedelta(0) <= ed - d <= timedelta(days=days):
            return ed
    return None


def fiscal_year_end_window(d, country, days=14):
    mmdd = cfg()["fiscal_year_end"].get(country or "*", "12-31")
    end = date(d.year, int(mmdd[:2]), int(mmdd[3:]))
    return timedelta(0) <= end - d < timedelta(days=days)
