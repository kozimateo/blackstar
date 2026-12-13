"""EU Transparency Register: registered interest representatives (lobbies), daily XML export (EC open data).
Organisations become entities (scheme `eu_tr`) with category, interests, lobbying cost and website, so P06 can link
meetings and favours to them."""
import io
import logging
import re
import xml.etree.ElementTree as ET

from core.archive import archive_bytes
from core.resolve import upsert_entity
from ingest.http import client, get

URL = "https://transparency-register.europa.eu/odplastorganisationxml_en"
log = logging.getLogger("ingest.eu_transparency")
COUNTRY = {"GREECE": "GR", "CYPRUS": "CY", "BELGIUM": "BE", "GERMANY": "DE", "FRANCE": "FR", "ITALY": "IT", "SPAIN": "ES",
           "NETHERLANDS": "NL", "UNITED KINGDOM": "GB", "UNITED STATES": "US", "LUXEMBOURG": "LU", "IRELAND": "IE",
           "AUSTRIA": "AT", "PORTUGAL": "PT", "SWEDEN": "SE", "DENMARK": "DK", "FINLAND": "FI", "POLAND": "PL",
           "SWITZERLAND": "CH", "CZECHIA": "CZ", "ROMANIA": "RO", "BULGARIA": "BG", "HUNGARY": "HU"}


_BADREF = re.compile(rb"&#(x[0-9a-fA-F]+|[0-9]+);")


def _clean(m):
    v = m.group(1)
    code = int(v[1:], 16) if v[:1] in (b"x", b"X") else int(v)
    return m.group(0) if code in (9, 10, 13) or (0x20 <= code < 0x7F) or code > 0x9F else b" "


def sanitize(xml_bytes):
    """The export is XML 1.1 and contains control-character references that XML 1.0 parsers reject."""
    return _BADREF.sub(_clean, xml_bytes)


def _t(el, path):
    x = el.find(path)
    return (x.text or "").strip() if x is not None and x.text else None


def load(session, xml_bytes=None, countries=None, transport=None):
    if xml_bytes is None:
        with client(transport, timeout=600) as c:
            xml_bytes = get(c, URL, max_bytes=400_000_000).content
    doc = archive_bytes(session, xml_bytes, url=URL, source="eu_transparency", content_type="application/xml")
    n = 0
    for _, el in ET.iterparse(io.BytesIO(sanitize(xml_bytes)), events=("end",)):
        if el.tag.rsplit("}", 1)[-1] != "interestRepresentative":
            continue
        cc = COUNTRY.get((_t(el, "headOffice/country") or "").upper())
        if countries and cc not in countries:
            el.clear()
            continue
        interests = [x.text for x in el.iter() if x.tag.endswith("interest") and x.text and x.text.strip()][:30]
        cost = _t(el, "financialData/closedYear/totalAnnualCosts/range/min") or _t(el, ".//absoluteCost")
        upsert_entity(session, "company", _t(el, "name/originalName") or _t(el, "identificationCode"), cc,
                      ids={"eu_tr": _t(el, "identificationCode")},
                      attrs={"website": _t(el, "webSiteURL"), "lobby_category": _t(el, "registrationCategory"),
                             "lobby_interests": interests or None, "lobby_cost_eur": cost, "address": _t(el, "headOffice/address"),
                             "postcode": _t(el, "headOffice/postCode"), "city": (_t(el, "headOffice/city") or "").lower() or None,
                             "eu_tr_registered": (_t(el, "registrationDate") or "")[:10] or None},
                      source_doc_id=doc.id)
        n += 1
        el.clear()
        if n % 2000 == 0:
            session.flush()
    session.flush()
    return n
