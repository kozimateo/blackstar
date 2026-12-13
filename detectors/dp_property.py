"""W6 Dirty Property Map flags. DP01 owner linked to sanctions or a politician; DP02 secrecy-jurisdiction owner with
no beneficial owner disclosed; DP03 price far above or below similar sales; DP04 sold just before sanctions hit."""
from datetime import date, timedelta

from core.models import PropertyTitle
from detectors.base import Detector, fingerprint, register
from engines import property as prop

INNOCENT = ["Name matches are not identity: check dates of birth and registration numbers", "Trusts and funds often hold property for many owners",
            "Registers lag: an owner may have been declared after our last download"]


def _out(pt, code, strength, metrics, summary, ents=()):
    return {"fingerprint": fingerprint(pt.title_number, code), "entity_ids": [pt.owner_id, *ents], "refs": {"property_title": pt.id},
            "strength": strength, "value_eur": pt.price_paid, "event_date": pt.added, "metrics": {**metrics, "title": pt.title_number,
            "owner": pt.owner_name, "owner_country": pt.owner_country, "postcode_district": (pt.postcode or "").split(" ")[0]}, "summary": summary}


@register
class DP01SanctionsOrPolitician(Detector):
    id, family, version = "DP01", "DP", "1.0"
    record_types = {"property_title"}
    description = "Overseas owner linked to sanctions or a politician"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for pt in session.query(PropertyTitle).filter(PropertyTitle.screen.isnot(None)):
            hits = [h for h in pt.screen or [] if h["kind"] in ("sanctions", "politician")]
            if hits:
                yield _out(pt, "DP01", 0.6 if hits[0]["kind"] == "sanctions" else 0.45, {"hits": hits},
                           f"{pt.owner_name} ({pt.owner_country}) owns {pt.title_number}; {hits[0]['kind']} match: {hits[0]['match']}",
                           [h.get("entity_id") for h in hits if h.get("entity_id")])


@register
class DP02SecrecyNoOwner(Detector):
    id, family, version = "DP02", "DP", "1.0"
    record_types = {"property_title"}
    description = "Secrecy-jurisdiction owner with no beneficial owner disclosed"
    innocent_reasons = INNOCENT + ["Exempt or pending registrations under the Economic Crime Act 2022"]

    def run(self, session, ctx):
        for pt in session.query(PropertyTitle).filter(PropertyTitle.removed.is_(None)):
            if (pt.owner_country or "") in prop.SECRECY and pt.beneficial_owners == []:
                yield _out(pt, "DP02", 0.4, {}, f"{pt.owner_name} ({pt.owner_country}) holds {pt.title_number} with no registered beneficial owner")


@register
class DP03PriceOff(Detector):
    id, family, version = "DP03", "DP", "1.0"
    record_types = {"property_title"}
    description = "Price far above or below similar sales nearby"
    innocent_reasons = INNOCENT + ["Commercial or multi-unit titles sell at very different prices than homes in the sector"]

    def run(self, session, ctx):
        for pt in session.query(PropertyTitle).filter(PropertyTitle.price_paid.isnot(None)):
            pc = prop.price_check(session, pt)
            if pc and (pc["ratio"] >= 4 or pc["ratio"] <= 0.25):
                yield _out(pt, "DP03", 0.3, pc, f"{pt.title_number}: paid £{pt.price_paid:,.0f} vs £{pc['median']:,.0f} median in {pc['sector']} (×{pc['ratio']})")


@register
class DP04SoldBeforeSanctions(Detector):
    id, family, version = "DP04", "DP", "1.0"
    record_types = {"property_title"}
    description = "Property sold shortly before the owner was sanctioned"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for pt in session.query(PropertyTitle).filter(PropertyTitle.removed.isnot(None), PropertyTitle.screen.isnot(None)):
            for h in pt.screen or []:
                listed = h.get("listed_since")
                if h["kind"] == "sanctions" and listed and date.fromisoformat(listed[:10]) - timedelta(days=180) <= pt.removed <= date.fromisoformat(listed[:10]):
                    yield _out(pt, "DP04", 0.55, {"hit": h, "removed": str(pt.removed)},
                               f"{pt.title_number} left {pt.owner_name} on {pt.removed} — {h['match']} was sanctioned on {listed[:10]}")
