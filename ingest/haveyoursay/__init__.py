"""EU "Have your say" (Better Regulation portal): feedback on Commission initiatives, for M1 Lobby Fingerprint.
Organisations only (companies, business associations, NGOs, unions, public authorities...). Feedback from individual
citizens is skipped entirely: we never store their names or text."""
import logging
from datetime import datetime

from core.archive import archive_bytes
from core.models import TextDoc
from core.resolve import upsert_entity
from ingest.http import client, get
from ingest.textutil import clean, doc_text

BRP = "https://ec.europa.eu/info/law/better-regulation"
log = logging.getLogger("ingest.haveyoursay")
INDIVIDUAL = {"EU_CITIZEN", "NON_EU_CITIZEN"}
ISO3 = {"BEL": "BE", "GRC": "GR", "CYP": "CY", "DEU": "DE", "FRA": "FR", "ITA": "IT", "ESP": "ES", "NLD": "NL", "AUT": "AT",
        "POL": "PL", "PRT": "PT", "SWE": "SE", "DNK": "DK", "FIN": "FI", "IRL": "IE", "LUX": "LU", "CZE": "CZ", "HUN": "HU",
        "ROU": "RO", "BGR": "BG", "HRV": "HR", "SVN": "SI", "SVK": "SK", "EST": "EE", "LVA": "LV", "LTU": "LT", "MLT": "MT",
        "GBR": "GB", "USA": "US", "CHE": "CH", "NOR": "NO"}


def _date(s):
    try:
        return datetime.strptime(s[:10], "%Y/%m/%d").date()
    except (TypeError, ValueError):
        return None


def publications(initiative_id, transport=None):
    with client(transport, timeout=60) as c:
        d = get(c, f"{BRP}/brpapi/groupInitiatives/{initiative_id}").json()
    return d, [p for p in d.get("publications") or [] if (p.get("totalFeedback") or 0) > 0]


def load_publication(session, pub_id, ref=None, max_pages=20, attachments=True, transport=None):
    n = skipped = 0
    with client(transport, timeout=90) as c:
        for page in range(max_pages):
            r = get(c, f"{BRP}/api/allFeedback", params={"publicationId": pub_id, "page": page, "size": 50})
            j = r.json()
            items = j.get("content") or []
            for f in items:
                if f.get("userType") in INDIVIDUAL or not (f.get("organization") or "").strip():
                    skipped += 1
                    continue
                key = f"hys:{f['id']}"
                if session.query(TextDoc).filter_by(source_key=key).first():
                    continue
                url = f"{BRP}/have-your-say/initiatives/feedback/F{f['id']}_en"
                doc = archive_bytes(session, str(f).encode()[:200_000], url=url, source="haveyoursay", content_type="application/json")
                text = f.get("feedback") or ""
                if attachments:
                    for att in (f.get("attachments") or [])[:3]:
                        if (att.get("pdfSize") or att.get("size") or 0) > 15_000_000:
                            continue
                        try:
                            a = get(c, f"{BRP}/api/download/{att['documentId']}", max_bytes=15_000_000)
                            text += "\n" + doc_text(a.content)
                        except Exception as e:  # noqa: BLE001
                            log.info("attachment %s: %s", att.get("documentId"), e)
                ids = {"eu_tr": f["tr_number"]} if f.get("tr_number") else {}
                kind = "public_body" if f.get("userType") == "PUBLIC_AUTHORITY" else "company"
                org = upsert_entity(session, kind, f["organization"].strip(), ISO3.get(f.get("country") or ""), ids=ids,
                                    attrs={"hys_user_type": f.get("userType")}, reuse_exact_name=not ids, source_doc_id=doc.id)
                session.add(TextDoc(source_key=key, kind="lobby", ref=ref or f.get("referenceInitiative"), title=f"Feedback by {org.canonical_name}",
                                    date=_date(f.get("dateFeedback")), org_id=org.id, lang=(f.get("language") or "").lower()[:8],
                                    text=clean(text)[:400_000], url=url, source_doc_id=doc.id))
                n += 1
            session.flush()
            if j.get("last", True) or not items:
                break
    return {"submissions": n, "individuals_skipped": skipped}


def load_initiative(session, initiative_id, transport=None, **kw):
    d, pubs = publications(initiative_id, transport)
    out = {"initiative": d.get("shortTitle"), "publications": len(pubs), "submissions": 0}
    for p in pubs:
        r = load_publication(session, p["id"], ref=d.get("reference") or p.get("reference"), transport=transport, **kw)
        out["submissions"] += r["submissions"]
    return out
