"""US FEC campaign finance (api.open.fec.gov). Individual contributions with the donor's employer, so P09 can link
a company (through its officers' or employees' donations) to a politician who later steers contracts to it.
Key: FEC_API_KEY (DEMO_KEY works for tests, heavily rate-limited)."""
import logging
from datetime import date

from core import config
from core.archive import archive_bytes
from core.models import Donation
from core.resolve import upsert_entity
from ingest.http import client, get

API = "https://api.open.fec.gov/v1"
log = logging.getLogger("ingest.fec")


def contributions_to(session, committee_id, recipient, min_amount=1000, max_pages=5, transport=None):
    """Itemised contributions to one candidate committee. Donors are stored only as their employer (company);
    individual donors' names are not kept."""
    key = config.get("FEC_API_KEY") or "DEMO_KEY"
    n, last = 0, {}
    with client(transport) as c:
        for _ in range(max_pages):
            params = {"api_key": key, "committee_id": committee_id, "min_amount": min_amount, "per_page": 100,
                      "sort": "-contribution_receipt_date", **last}
            r = get(c, f"{API}/schedules/schedule_a/", params=params)
            j = r.json()
            doc = archive_bytes(session, r.content, url=f"{API}/schedules/schedule_a/?committee_id={committee_id}", source="fec",
                                content_type="application/json")
            for x in j.get("results", []):
                emp = (x.get("contributor_employer") or "").strip()
                if not emp or emp.upper() in ("SELF", "SELF-EMPLOYED", "SELF EMPLOYED", "RETIRED", "NONE", "N/A", "NOT EMPLOYED"):
                    continue
                employer = upsert_entity(session, "company", emp, "US", source_doc_id=doc.id, reuse_exact_name=True)
                sk = f"fec:{x.get('sub_id')}"
                if session.query(Donation).filter_by(source_key=sk).first():
                    continue
                session.add(Donation(source_key=sk, donor_id=None, recipient_id=recipient.id, employer_id=employer.id,
                                     date=date.fromisoformat(x["contribution_receipt_date"][:10]) if x.get("contribution_receipt_date") else None,
                                     amount=x.get("contribution_receipt_amount"), currency="USD", source_doc_id=doc.id))
                n += 1
            last = (j.get("pagination") or {}).get("last_indexes") or {}
            if not last:
                break
    session.flush()
    return n
