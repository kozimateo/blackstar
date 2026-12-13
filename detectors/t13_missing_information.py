"""T13: missing information: no winner named, no bidder count on a competitive tender, or no source document."""
from detectors._frame import COMPETITIVE, frame
from detectors.base import Detector, fingerprint, register


@register
class T13MissingInformation(Detector):
    id, family, version = "T13", "T", "1.0"
    record_types = {"contract", "tender"}
    description = "Key facts missing from the published record"
    innocent_reasons = ["Sloppy publishing", "Information published in a different system"]

    def run(self, session, ctx):
        for c in frame(session, ctx)["contracts"]:
            if (c["value"] or 0) < 50_000:
                continue
            miss = []
            if c["supplier"] is None:
                miss.append("winner")
            if c["proc"] in COMPETITIVE and c["proc"] is not None and c["n_bidders"] is None:
                miss.append("number of bids")
            if not c["doc"]:
                miss.append("source document")
            if miss:
                yield {"fingerprint": fingerprint(c["id"]), "entity_ids": [c["buyer"]] + ([c["supplier"]] if c["supplier"] else []),
                       "refs": {"contract": c["id"]}, "strength": 0.2, "value_eur": c["value"], "event_date": c["award"],
                       "metrics": {"missing": miss}, "evidence_doc_ids": [c["doc"]] if c["doc"] else [],
                       "summary": "Published without: " + ", ".join(miss)}
