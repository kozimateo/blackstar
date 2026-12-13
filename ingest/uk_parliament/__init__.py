"""UK Parliament: current MPs (Members API) and the Register of Members' Financial Interests (Interests API)."""
import logging
from datetime import date

from core.archive import archive_bytes
from core.models import Declaration, Position
from core.resolve import upsert_entity
from ingest.http import client, get

MEMBERS = "https://members-api.parliament.uk/api/Members/Search"
INTERESTS = "https://interests-api.parliament.uk/api/v1/Interests"
log = logging.getLogger("ingest.uk_parliament")


def load_members(session, house=1, transport=None, max_members=700):
    out, skip = [], 0
    with client(transport) as c:
        body = upsert_entity(session, "public_body", "House of Commons" if house == 1 else "House of Lords", "GB",
                             ids={"wikidata": "Q11005" if house == 1 else "Q11007"})
        while skip < max_members:
            r = get(c, MEMBERS, params={"House": house, "IsCurrentMember": "true", "skip": skip, "take": 20})
            items = r.json().get("items", [])
            if not items:
                break
            doc = archive_bytes(session, r.content, url=f"{MEMBERS}?House={house}&skip={skip}", source="uk_parliament",
                                content_type="application/json")
            for it in items:
                v = it["value"]
                m = v.get("latestHouseMembership") or {}
                p = upsert_entity(session, "person", v["nameDisplayAs"], "GB", ids={"uk_mp": str(v["id"])},
                                  attrs={"party": (v.get("latestParty") or {}).get("name"), "public_figure": True}, source_doc_id=doc.id)
                key = f"uk:{v['id']}:{house}"
                pos = session.query(Position).filter_by(source_key=key).first() or Position(source_key=key)
                pos.person_id, pos.body_id, pos.role = p.id, body.id, "Member of Parliament" if house == 1 else "Member of the House of Lords"
                pos.start = date.fromisoformat(m["membershipStartDate"][:10]) if m.get("membershipStartDate") else None
                pos.party, pos.source_doc_id = (v.get("latestParty") or {}).get("name"), doc.id
                session.add(pos)
                out.append(p)
            skip += 20
    session.flush()
    return out


def load_interests(session, person, transport=None):
    mp_id = next((i.value for i in person.identifiers if i.scheme == "uk_mp"), None) if hasattr(person, "identifiers") else None
    if not mp_id:
        from core.models import Identifier
        x = session.query(Identifier).filter_by(entity_id=person.id, scheme="uk_mp").first()
        mp_id = x.value if x else None
    if not mp_id:
        return None
    with client(transport) as c:
        r = get(c, INTERESTS, params={"MemberId": mp_id, "Take": 100})
    j = r.json()
    doc = archive_bytes(session, r.content, url=f"{INTERESTS}?MemberId={mp_id}", source="uk_parliament", content_type="application/json")
    items = [{"category": (x.get("category") or {}).get("name"), "summary": x.get("summary"),
              "registered": (x.get("registrationDate") or "")[:10]} for x in j.get("items", [])]
    year = date.today().year
    d = session.query(Declaration).filter_by(person_id=person.id, year=year).first() or Declaration(person_id=person.id, year=year)
    d.interests = {"items": items, "sectors": sectors_from_text(" ".join((i["summary"] or "") for i in items))}
    d.source_doc_id = doc.id
    session.add(d)
    session.flush()
    return d


SECTOR_WORDS = {"energy": ["energy", "oil", "gas", "renewable", "electric"], "finance": ["bank", "fund", "investment", "capital", "insurance"],
                "health": ["pharma", "health", "medical", "hospital"], "defence": ["defence", "defense", "arms", "military"],
                "property": ["property", "rental", "landlord", "real estate"], "tech": ["software", "technology", "digital", "data"],
                "agriculture": ["farm", "agricultur"], "media": ["media", "newspaper", "broadcast", "television"],
                "construction": ["construction", "building", "infrastructure"], "transport": ["airline", "rail", "shipping", "transport"]}


def sectors_from_text(t):
    t = (t or "").lower()
    return sorted(k for k, words in SECTOR_WORDS.items() if any(w in t for w in words))
