"""European Parliament roll-call votes via HowTheyVote.eu (open data, ODbL). Bills get a sector from the responsible
committee; votes are kept for MEPs of the configured countries (HTV_COUNTRIES, default GR,CY)."""
import logging
from datetime import date

from core import config
from core.archive import archive_bytes
from core.models import Bill, Vote
from core.resolve import upsert_entity
from ingest.http import client, get

API = "https://howtheyvote.eu/api"
log = logging.getLogger("ingest.howtheyvote")
COMMITTEE_SECTOR = {"AGRI": "agriculture", "ECON": "finance", "ITRE": "energy-industry-tech", "ENVI": "environment-health",
                    "TRAN": "transport", "IMCO": "consumer-market", "INTA": "trade", "BUDG": "budget", "CONT": "budget-control",
                    "EMPL": "employment", "JURI": "legal", "LIBE": "justice-home", "AFET": "foreign-affairs", "SEDE": "defence",
                    "PECH": "fisheries", "REGI": "regional", "CULT": "culture-education", "AFCO": "constitutional",
                    "FEMM": "equality", "PETI": "petitions", "DEVE": "development", "SANT": "health", "HOUS": "housing"}


def sync(session, since=None, max_pages=20, transport=None):
    countries = set((config.get("HTV_COUNTRIES") or "GR,CY").split(","))
    n_b = n_v = 0
    with client(transport, timeout=60) as c:
        for page in range(1, max_pages + 1):
            lst = get(c, f"{API}/votes", params={"page": page, "page_size": 50}).json()
            stop = False
            for item in lst.get("results", []):
                d = date.fromisoformat(item["timestamp"][:10])
                if since and d < since:
                    stop = True
                    break
                key = f"htv:{item['id']}"
                if session.query(Bill).filter_by(source_key=key).first():
                    continue
                r = get(c, f"{API}/votes/{item['id']}")
                v = r.json()
                doc = archive_bytes(session, r.content, url=f"https://howtheyvote.eu/votes/{item['id']}", source="howtheyvote",
                                    content_type="application/json")
                comm = [x.get("code") for x in v.get("responsible_committees") or []]
                bill = Bill(source_key=key, title=v.get("display_title"), date=d, body="EP",
                            sector=COMMITTEE_SECTOR.get(comm[0]) if comm else ((v.get("topics") or [{}])[0].get("code")),
                            url=f"https://howtheyvote.eu/votes/{item['id']}", source_doc_id=doc.id)
                session.add(bill)
                session.flush()
                n_b += 1
                for mv in v.get("member_votes") or []:
                    m = mv["member"]
                    cc = (m.get("country") or {}).get("iso_alpha_2")
                    if cc not in countries:
                        continue
                    p = upsert_entity(session, "person", m.get("full_name") or f"{m.get('first_name')} {m.get('last_name')}", cc,
                                      ids={"ep_mep": str(m["id"])},
                                      attrs={"ep_group": (m.get("group") or {}).get("code"),
                                             "national_party": (m.get("national_party") or {}).get("label"), "public_figure": True},
                                      source_doc_id=doc.id)
                    session.add(Vote(person_id=p.id, bill_id=bill.id, date=d, value=mv.get("position")))
                    n_v += 1
                session.flush()
            if stop or not lst.get("has_next"):
                break
    return {"bills": n_b, "votes": n_v}
