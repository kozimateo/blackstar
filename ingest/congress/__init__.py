"""US Congress API (api.congress.gov, key CONGRESS_API_KEY): current members and committee meetings (events for
P03 trades-before-events). Skipped and logged without a key."""
import logging
from datetime import date

from core import config
from core.archive import archive_bytes
from core.models import Position, PublicEvent
from core.resolve import upsert_entity
from ingest.http import client, get
from ingest.uk_parliament import sectors_from_text

API = "https://api.congress.gov/v3"
log = logging.getLogger("ingest.congress")


def enabled():
    return config.has("CONGRESS_API_KEY")


def load_members(session, transport=None, max_pages=3):
    if not enabled():
        log.info("congress skipped: CONGRESS_API_KEY not set")
        return 0
    n, off = 0, 0
    with client(transport) as c:
        for _ in range(max_pages):
            r = get(c, f"{API}/member", params={"api_key": config.get("CONGRESS_API_KEY"), "currentMember": "true",
                                                "limit": 250, "offset": off, "format": "json"})
            doc = archive_bytes(session, r.content, url=f"{API}/member?offset={off}", source="congress", content_type="application/json")
            members = r.json().get("members", [])
            for m in members:
                p = upsert_entity(session, "person", m.get("name", ""), "US", ids={"bioguide": m["bioguideId"]},
                                  attrs={"party": m.get("partyName"), "state": m.get("state"), "public_figure": True}, source_doc_id=doc.id)
                terms = ((m.get("terms") or {}).get("item") or [])
                chamber = terms[-1].get("chamber") if terms else None
                body = upsert_entity(session, "public_body", "US House of Representatives" if chamber == "House of Representatives" else "US Senate", "US",
                                     reuse_exact_name=True)
                key = f"congress:{m['bioguideId']}"
                pos = session.query(Position).filter_by(source_key=key).first() or Position(source_key=key)
                pos.person_id, pos.body_id, pos.role, pos.party, pos.source_doc_id = p.id, body.id, chamber or "Member of Congress", m.get("partyName"), doc.id
                if terms and terms[-1].get("startYear"):
                    pos.start = date(int(terms[-1]["startYear"]), 1, 3)
                session.add(pos)
                n += 1
            if len(members) < 250:
                break
            off += 250
    session.flush()
    return n


def load_committee_meetings(session, congress=119, chamber="house", transport=None, max_pages=4):
    if not enabled():
        return 0
    n, off = 0, 0
    with client(transport) as c:
        for _ in range(max_pages):
            r = get(c, f"{API}/committee-meeting/{congress}/{chamber}",
                    params={"api_key": config.get("CONGRESS_API_KEY"), "limit": 250, "offset": off, "format": "json"})
            items = r.json().get("committeeMeetings", [])
            for it in items:
                ev = r2 = None
                try:
                    r2 = get(c, it["url"], params={"api_key": config.get("CONGRESS_API_KEY"), "format": "json"})
                    ev = r2.json().get("committeeMeeting", {})
                except Exception:  # noqa: BLE001
                    continue
                key = f"congress-meeting:{ev.get('eventId')}"
                if session.query(PublicEvent).filter_by(source_key=key).first():
                    continue
                title = ev.get("title") or ""
                comm = " ".join(x.get("name", "") for x in ((ev.get("committees") or {}).get("item") or []))
                doc = archive_bytes(session, r2.content, url=it["url"].split("?")[0], source="congress", content_type="application/json")
                secs = sectors_from_text(title + " " + comm)
                session.add(PublicEvent(source_key=key, kind="hearing", date=date.fromisoformat(ev["date"][:10]) if ev.get("date") else None,
                                        sector=secs[0] if secs else None, title=f"{comm}: {title}"[:2000], source_doc_id=doc.id))
                n += 1
            if len(items) < 250:
                break
            off += 250
    session.flush()
    return n
