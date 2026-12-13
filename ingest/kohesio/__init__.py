"""Kohesio (European Commission): every EU cohesion-policy project with its location, budget and dates.
Country CSV exports from kohesio.ec.europa.eu. For Ghost Projects we keep infrastructure-type projects only (things
that should be visible from space), and organisations as beneficiaries; grants to private individuals are skipped."""
import csv
import io
import re
from collections import Counter
from datetime import datetime

from core.archive import archive_bytes
from core.models import ProjectSite
from core.normalize import looks_like_business
from core.resolve import upsert_entity
from ingest.http import client, get

URL = "https://kohesio.ec.europa.eu/api/data/object?id=data/projects-{period}/latest/{cc}-pp{p}-latest.csv"
# 2014-2020 intervention categories whose result should show on satellite images (works, not services)
VISIBLE = {"005", "009", "010", "011", "012", "013", "014", "016", "017", "018", "019", "020", "021", "022", "024", "025",
           "026", "027", "028", "029", "030", "031", "032", "033", "034", "035", "036", "037", "038", "039", "040", "041",
           "042", "043", "049", "050", "051", "052", "053", "054", "055", "077", "079", "087", "088", "089", "090",
           "091", "092", "094"}
LIGHT = {"005", "013", "014", "016", "043", "053", "054", "092", "094"}  # projects that should add night-time light
PUBLIC_WORDS = re.compile(r"(δήμος|δημος|περιφέρεια|περιφερεια|υπουργ|ministry|municipality|region|authority|"
                          r"δ\.ε\.υ\.α|δευα|οργανισμός|οργανισμος|university|πανεπιστήμιο|σύνδεσμος|συνδεσμος|"
                          r"εταιρεία|α\.ε\.|αε\b|ε\.π\.ε|ike|ι\.κ\.ε|ltd|s\.a\.|kentro|κέντρο|ίδρυμα|νοσοκομ)", re.I)
PT = re.compile(r"Point\(\s*([-\d.]+)\s+([-\d.]+)\s*\)")


def _d(s):
    try:
        return datetime.strptime(s.strip(), "%d/%m/%Y").date()
    except (AttributeError, ValueError):
        return None


def _f(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _one(code):
    """Single NUTS code, or None for multi-region projects (they get a placeholder point)."""
    code = (code or "").strip()
    return code if code and "|" not in code and len(code) <= 8 else None


def is_org(name):
    return bool(name) and (looks_like_business(name) or bool(PUBLIC_WORDS.search(name)))


def load(session, cc="GR", period="2014-2020", data=None, min_budget=100_000, transport=None):
    p = period[2:4] + "-" + period[7:9]
    url = URL.format(period=period, cc=cc, p=p)
    if data is None:
        with client(transport, timeout=600) as c:
            data = get(c, url, max_bytes=600_000_000).content
    doc = archive_bytes(session, data, url=url, source="kohesio", content_type="text/csv")
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig", "replace"))))
    pts = Counter(r.get("Coordinates") for r in rows if r.get("Coordinates"))
    n = skipped_person = 0
    for r in rows:
        cat = (r.get("Category_Of_Intervention") or "").split(";")[0].strip().zfill(3)
        budget = _f(r.get("Total_Eligible_Expenditure_amount"))
        m = PT.search(r.get("Coordinates") or "")
        if cat not in VISIBLE or not m or (budget or 0) < min_budget:
            continue
        key = "kohesio:" + r["Operation_Unique_Identifier"].rsplit("/", 1)[-1]
        if session.query(ProjectSite.id).filter_by(source_key=key).first():
            continue
        name = (r.get("Beneficiary_Name") or "").strip()
        ben = None
        if is_org(name):
            ben = upsert_entity(session, "public_body" if PUBLIC_WORDS.search(name) and not looks_like_business(name) else "company",
                                name, cc, reuse_exact_name=True, source_doc_id=doc.id).id
        elif name:
            skipped_person += 1
        session.add(ProjectSite(
            source_key=key, programme=(r.get("Programme_Code") or "")[:120], name=(r.get("Operation_Name_Programme_Language") or r.get("Operation_Name_English") or "")[:2000],
            lat=float(m.group(2)), lon=float(m.group(1)), funded_amount=budget, region=(r.get("NUTS2_Label") or "")[:120] or None, country=cc,
            beneficiary_id=ben, source_doc_id=doc.id, start_date=_d(r.get("Operation_Start_Date")), end_date=_d(r.get("Operation_End_Date")),
            category=cat, category_label=(r.get("Category_Label") or "")[:500], fund=r.get("Fund_Code"),
            nuts2=_one(r.get("NUTS2_Code")), nuts3=_one(r.get("NUTS3_Code")), shared_point=pts[r.get("Coordinates")],
            claimed_status="ongoing", url=r["Operation_Unique_Identifier"]))
        n += 1
        if n % 2000 == 0:
            session.flush()
    session.flush()
    return {"projects": n, "rows": len(rows), "individual_beneficiaries_not_stored": skipped_person}
