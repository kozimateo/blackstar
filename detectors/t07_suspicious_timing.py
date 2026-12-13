"""T07: suspicious timing: last 14 days of the fiscal year, within 60 days before an election, weekend or holiday."""
from detectors._calendar import fiscal_year_end_window, is_holiday, near_election
from detectors._frame import docs, frame
from detectors.base import Detector, fingerprint, register


@register
class T07SuspiciousTiming(Detector):
    id, family, version = "T07", "T", "1.0"
    record_types = {"contract"}
    description = "Awarded at year-end, just before an election, or on a weekend/holiday"
    innocent_reasons = ["Budget cycles push spending to year-end", "Electronic systems timestamp weekend uploads"]

    def run(self, session, ctx):
        for c in frame(session, ctx)["contracts"]:
            d = c["award"]
            if not d or (c["value"] or 0) < 10000:
                continue
            why, s = [], 0.0
            el = near_election(d, c["country"])
            if el:
                why.append(f"{(el - d).days} days before the {el} election")
                s = 0.4
            if fiscal_year_end_window(d, c["country"]):
                why.append("in the last 14 days of the fiscal year")
                s = max(s, 0.3)
            if d.weekday() >= 5 or is_holiday(d, c["country"]):
                why.append("on a weekend or public holiday")
                s = max(s, 0.2)
            if why:
                yield {"fingerprint": fingerprint(c["id"]), "entity_ids": [c["buyer"], c["supplier"]], "refs": {"contract": c["id"]},
                       "strength": s, "value_eur": c["value"], "event_date": d, "metrics": {"why": why},
                       "evidence_doc_ids": docs(c["doc"]), "summary": "Awarded " + "; ".join(why)}
