"""M6 Promise Ledger flags. R01 deadline passed with nothing funded; R02 funded but nothing visible on the ground;
R03 the same promise announced again (how many times, over how many years). Promises are by governments and
officials in their public role; the flag is about the promise, quoted with its source."""
from collections import defaultdict
from datetime import date

import re

from core.models import Promise
from detectors.base import Detector, fingerprint, register

# R01 is about things that get built or bought through tenders; pure funding/budget lines rarely have a contract
PHYSICAL = re.compile(r"\b(build|built|construct|open(?:ed|ing)?|deliver(?:ed|ing)? \d|new (?:homes|hospitals?|schools?|stations?|bridges?|roads?|prisons?|"
                      r"surger|clinics?|classrooms?|beds|chargers|flood schemes?)|upgrade[sd]? (?:the )?(?:road|rail|station|line|junction)|"
                      r"κατασκευ|ανέγερσ|νέ[αοε]ς? (?:σχολ|νοσοκομ|σταθμ|γέφυρ|δρόμ))", re.I)

INNOCENT = ["Funding may sit in a budget line or programme we don't read", "Projects can be renamed or merged",
            "The deadline may have been officially changed (check later statements)"]


@register
class R01NothingFunded(Detector):
    id, family, version = "R01", "R", "1.0"
    record_types = {"promise"}
    description = "Promise deadline passed with nothing funded"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        today = ctx.get("today") or date.today()
        for p in session.query(Promise).filter(Promise.deadline < today, Promise.status.in_(("overdue", "abandoned"))):
            if any(lk["kind"] in ("funded", "tendered", "contracted") for lk in p.links or []):
                continue
            if not PHYSICAL.search(p.quote or "") or re.search(r"\b(provided|delivered|spent|was|were|has been|have been)\b", (p.quote or "")[:80], re.I):
                continue   # funding lines and past-tense statements are not delivery promises
            if p.checked_at is None:   # never linked: we can't say nothing was funded
                continue
            yield {"fingerprint": fingerprint(p.source_key), "entity_ids": p.person_ids or [], "refs": {"promise": p.id},
                   "strength": 0.4, "event_date": p.deadline, "value_eur": p.amount if p.currency == "EUR" else None,
                   "metrics": {"who": p.who, "org": p.org, "said": str(p.said), "deadline": str(p.deadline), "quote": p.quote[:400], "url": p.url},
                   "summary": f"“{p.what[:120]}” — deadline {p.deadline:%b %Y} passed; no funding, tender or contract found"}


@register
class R02FundedNotVisible(Detector):
    id, family, version = "R02", "R", "1.0"
    record_types = {"promise"}
    description = "Promise funded or contracted but nothing visible on the ground"
    innocent_reasons = INNOCENT + ["Works can be indoors or too small for 10 m satellite pixels", "Clouds may hide recent passes"]

    def run(self, session, ctx):
        for p in session.query(Promise).filter(Promise.sat_check.isnot(None)):
            sc = p.sat_check or {}
            if sc.get("built") is not False or not sc.get("conclusive"):
                continue
            if not any(lk["kind"] in ("funded", "contracted") for lk in p.links or []):
                continue
            yield {"fingerprint": fingerprint(p.source_key), "entity_ids": p.person_ids or [], "refs": {"promise": p.id},
                   "strength": 0.45, "event_date": p.deadline, "metrics": {"sat": sc, "links": len(p.links or []), "quote": p.quote[:400]},
                   "summary": f"“{p.what[:120]}” — money committed but no new construction seen by satellite at the site"}


@register
class R03Reannounced(Detector):
    id, family, version = "R03", "R", "1.0"
    record_types = {"promise"}
    description = "The same promise announced again"
    innocent_reasons = ["Progress updates repeat the original promise", "A promise can be confirmed again after an election"]

    def run(self, session, ctx):
        groups = defaultdict(list)
        for p in session.query(Promise).filter(Promise.cluster_id.isnot(None)):
            groups[p.cluster_id].append(p)
        for cid, ps in groups.items():
            dates = sorted({p.said for p in ps})
            if len(dates) < 2 or (dates[-1] - dates[0]).days < 60:
                continue
            first = min(ps, key=lambda p: p.said)
            years = round((dates[-1] - dates[0]).days / 365.25, 1)
            yield {"fingerprint": fingerprint(first.source_key, "R03"), "entity_ids": first.person_ids or [], "refs": {"promise": [p.id for p in ps]},
                   "strength": 0.3 if len(dates) < 4 else 0.45, "event_date": dates[-1],
                   "metrics": {"times": len(dates), "years": years, "first": str(dates[0]), "last": str(dates[-1]), "org": first.org,
                               "quotes": [{"said": str(p.said), "quote": p.quote[:240], "url": p.url} for p in sorted(ps, key=lambda p: p.said)][:12]},
                   "summary": f"Announced {len(dates)} times over {years} years: “{first.what[:110]}”"}
