"""US Lobbying Disclosure Act filings (lda.senate.gov API; optional key LDA_API_KEY raises rate limits).
Clients become company entities; each filing's covered agencies/issues become a lobby contact (LobbyMeeting with
the government body) for P06."""
import logging
from datetime import date

from core import config
from core.archive import archive_bytes
from core.models import LobbyMeeting
from core.resolve import upsert_entity
from ingest.http import client, get

API = "https://lda.senate.gov/api/v1"
log = logging.getLogger("ingest.lda")


def load(session, year, client_name=None, transport=None, max_pages=5):
    headers = {"Authorization": f"Token {config.get('LDA_API_KEY')}"} if config.has("LDA_API_KEY") else {}
    n, url, params = 0, f"{API}/filings/", {"filing_year": year, "page_size": 25}
    if client_name:
        params["client_name"] = client_name
    with client(transport, headers=headers) as c:
        for _ in range(max_pages):
            r = get(c, url, params=params)
            j = r.json()
            doc = archive_bytes(session, r.content, url=r.url.__str__(), source="lda", content_type="application/json")
            for f in j.get("results", []):
                cl = f.get("client") or {}
                org = upsert_entity(session, "company", cl.get("name") or "unknown client", "US", reuse_exact_name=True, source_doc_id=doc.id)
                for act in f.get("lobbying_activities") or []:
                    for gov in act.get("government_entities") or []:
                        body = upsert_entity(session, "public_body", gov.get("name"), "US", reuse_exact_name=True)
                        posted = (f.get("dt_posted") or "")[:10]
                        session.add(LobbyMeeting(person_id=None, org_id=org.id, date=date.fromisoformat(posted) if posted else None,
                                                 topic=f"{act.get('general_issue_code_display') or ''}: {(act.get('description') or '')[:500]}"
                                                       f" | body:{body.id}", source_doc_id=doc.id))
                        n += 1
            url, params = j.get("next"), None
            if not url:
                break
    session.flush()
    return n
