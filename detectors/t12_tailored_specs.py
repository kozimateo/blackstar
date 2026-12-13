"""T12: specs written for one supplier. With ANTHROPIC_API_KEY and tender text, Claude reads the documents (quotes +
pages). Without it: brand names in the tender title/text with no 'or equivalent' wording."""
import re

from detectors._frame import frame
from detectors.base import Detector, fingerprint, register

BRANDS = ["microsoft", "cisco", "oracle", "sap", "hewlett", " hp ", "dell", "lenovo", "apple", "ibm", "vmware", "fortinet",
          "siemens", "philips", "toyota", "mercedes", "volkswagen", "caterpillar", "komatsu", "xerox", "canon", "ricoh",
          "kyocera", "autodesk", "esri", "adobe", "samsung", "huawei", "bosch", "abb", "schneider", "medtronic", "roche",
          "abbott", "becton", "olympus", "stryker", "johnson & johnson", "ge healthcare"]
EQUIV = re.compile(r"ή ισοδύναμ|ή αντίστοιχ|or equivalent|ou équivalent|o equivalente|oder gleichwertig", re.I)


@register
class T12TailoredSpecs(Detector):
    id, family, version = "T12", "T", "1.0"
    record_types = {"tender"}
    description = "Tender names a brand without allowing equivalents"
    innocent_reasons = ["Compatibility with installed equipment", "Brand named only as an example"]

    def run(self, session, ctx):
        for t in frame(session, ctx)["tenders"].values():
            text = " " + (t["title"] or "").lower() + " " + str((t["extra"] or {}).get("spec_text", "")).lower() + " "
            found = [b.strip() for b in BRANDS if b in text]
            if found and not EQUIV.search(text):
                yield {"fingerprint": fingerprint(t["id"]), "entity_ids": [t["buyer"]], "refs": {"tender": t["id"]},
                       "strength": 0.3, "value_eur": t["value"], "event_date": t["pub"], "metrics": {"brands": found},
                       "evidence_doc_ids": [t["doc"]] if t["doc"] else [],
                       "summary": f"Tender names {', '.join(found)} without 'or equivalent'"}
