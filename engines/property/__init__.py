"""W6 Dirty Property Map: property owned through overseas companies.

Data: HM Land Registry "Overseas companies that own property in England and Wales" (OCOD; free, but downloaded with
Kozi's own HMLR account into data/property/ — we never log in for him), its monthly change files, the Register of
Overseas Entities and its registrable beneficial owners (Companies House API, COMPANIES_HOUSE_API_KEY), HMLR Price Paid
Data (open, OGL) for comparable sales, sanctions lists (official lists + OpenSanctions when enabled), Power Map
(politicians, public role only) and ICIJ Offshore Leaks (ODbL, a lead not an identity).
DP01 owner linked to sanctions or a politician; DP02 secrecy-jurisdiction owner with no beneficial owner disclosed;
DP03 price far above or below similar sales nearby (laundering signal); DP04 sold shortly before the owner was sanctioned.
Owners here are companies; people appear only as registered beneficial owners or listed sanctioned persons/officials."""
import csv
import logging
import re
import statistics
from datetime import date, datetime
from pathlib import Path

from core import config

log = logging.getLogger("engines.property")
SECRECY = {"BRITISH VIRGIN ISLANDS", "CAYMAN ISLANDS", "JERSEY", "GUERNSEY", "ISLE OF MAN", "BERMUDA", "BAHAMAS", "PANAMA", "SEYCHELLES",
           "BELIZE", "MARSHALL ISLANDS", "ANGUILLA", "TURKS AND CAICOS ISLANDS", "GIBRALTAR", "LIECHTENSTEIN", "MONACO", "SAMOA", "VANUATU",
           "NEVIS", "ST KITTS AND NEVIS", "SAINT KITTS AND NEVIS", "LUXEMBOURG", "CYPRUS", "UNITED ARAB EMIRATES", "DELAWARE"}


def _d(s):
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime((s or "").strip(), fmt).date()
        except ValueError:
            continue
    return None


def _money(s):
    try:
        return float(re.sub(r"[^\d.]", "", s or "")) or None
    except ValueError:
        return None


def load_ocod(session, path, change=False):
    """OCOD full file (or a change-only file with 'Change Indicator' A/D) → PropertyTitle rows."""
    from core.models import PropertyTitle
    n = 0
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        for r in csv.DictReader(f):
            tn = (r.get("Title Number") or "").strip()
            if not tn:
                continue
            ind = (r.get("Change Indicator") or "A").strip().upper()
            pt = session.query(PropertyTitle).filter_by(title_number=tn).first()
            if change and ind == "D":
                if pt and not pt.removed:
                    pt.removed = _d(r.get("Change Date")) or date.today()
                continue
            pt = pt or PropertyTitle(title_number=tn)
            pt.tenure = (r.get("Tenure") or "")[:20]
            pt.address = (r.get("Property Address") or "")[:400]
            pt.postcode = (r.get("Postcode") or "").strip().upper()[:10] or None
            pt.district = (r.get("District") or "")[:80]
            pt.price_paid = _money(r.get("Price Paid"))
            pt.owner_name = (r.get("Proprietor Name (1)") or "")[:300]
            pt.owner_number = (r.get("Company Registration No. (1)") or "")[:40] or None
            pt.owner_country = (r.get("Country Incorporated (1)") or "").strip().upper()[:60] or None
            pt.owner_category = (r.get("Proprietorship Category (1)") or "")[:60]
            pt.added = _d(r.get("Date Proprietor Added")) or pt.added
            pt.removed = None
            session.add(pt)
            n += 1
            if n % 5000 == 0:
                session.flush()
    session.flush()
    return n


def load_price_paid(session, path):
    """HMLR Price Paid Data CSV (no header): id, price, date, postcode, type, new, tenure, ... → sector medians."""
    from core.models import PriceSector
    agg = {}
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f):
            if len(row) < 7:
                continue
            try:
                price, when, pc, ptype = float(row[1]), row[2][:4], row[3].strip().upper(), row[4]
            except ValueError:
                continue
            sector = _sector(pc)
            if sector:
                agg.setdefault((sector, ptype, when), []).append(price)
    for (sector, ptype, year), v in agg.items():
        session.merge(PriceSector(key=f"{sector}|{ptype}|{year}", sector=sector, ptype=ptype, year=int(year), n=len(v), median=statistics.median(v)))
    session.flush()
    return len(agg)


def _sector(pc):
    m = re.match(r"^([A-Z]{1,2}\d[A-Z\d]?)\s*(\d)[A-Z]{2}$", (pc or "").replace("  ", " ").strip())
    return f"{m.group(1)} {m.group(2)}" if m else None


def price_check(session, pt):
    """Compare the price paid with the median of sales in the same postcode sector and year (all property types)."""
    from core.models import PriceSector
    sec = _sector(pt.postcode)
    if not (sec and pt.price_paid and pt.added):
        return None
    rows = session.query(PriceSector).filter(PriceSector.sector == sec, PriceSector.year.between(pt.added.year - 1, pt.added.year + 1)).all()
    n = sum(r.n for r in rows)
    if n < 10:
        return None
    med = statistics.median([r.median for r in rows for _ in range(min(r.n, 50))])
    return {"sector": sec, "sales": n, "median": med, "ratio": round(pt.price_paid / med, 2)}


def _norm(s):
    s = re.sub(r"\b(ltd|limited|inc|corp|corporation|sa|s\.a\.|llc|plc|co|company|holdings?|trust|foundation|establishment)\b\.?", " ", (s or "").lower())
    return " ".join(re.findall(r"[a-z0-9]+", s))


def screen(session, pt):
    """Owner (and its registered beneficial owners) against sanctions entries, Power Map people and ICIJ leaks."""
    from rapidfuzz import fuzz
    from core.models import Entity, LeakNode, Position, SanctionEntry
    names = [pt.owner_name] + [b.get("name") for b in (pt.beneficial_owners or []) if b.get("name")]
    hits = []
    for nm in names:
        nn = _norm(nm)
        if len(nn) < 5:
            continue
        for e in session.query(SanctionEntry).filter(SanctionEntry.name_latin.ilike(f"%{nn.split()[0]}%")).limit(200):
            sc = fuzz.token_set_ratio(nn, _norm(e.name))
            if sc >= 92 and "sanction" in (e.topics or []):
                hits.append({"kind": "sanctions", "name": nm, "match": e.name, "id": e.id, "score": sc, "datasets": (e.datasets or [])[:4],
                             "listed_since": None})   # filled from official lists that publish the listing date
        pids = {p for (p,) in session.query(Position.person_id).distinct()}
        for e in session.query(Entity).filter(Entity.kind == "person", Entity.name_latin.ilike(f"%{nn.split()[-1]}%")).limit(300):
            if e.id in pids and fuzz.token_sort_ratio(nn, _norm(e.canonical_name)) >= 95 and nm != pt.owner_name:
                hits.append({"kind": "politician", "name": nm, "entity_id": e.id, "match": e.canonical_name})
        for ln in session.query(LeakNode).filter(LeakNode.name.ilike(f"%{nn.split()[0]}%")).limit(100) if nm == pt.owner_name else ():
            if fuzz.token_set_ratio(nn, _norm(ln.name)) >= 95:
                hits.append({"kind": "offshore_leaks", "name": nm, "match": ln.name, "id": ln.id})
    return hits


def beneficial_owners(session, pt, transport=None):
    """Register of Overseas Entities via Companies House (overseas entity number OE…) → registrable beneficial owners."""
    key = config.get("COMPANIES_HOUSE_API_KEY")
    if not key or not pt.owner_number or not pt.owner_number.upper().startswith("OE"):
        return None
    from ingest.http import client
    with client(transport, auth=(key, ""), timeout=30) as c:
        r = c.get(f"https://api.company-information.service.gov.uk/company/{pt.owner_number.upper()}/persons-with-significant-control")
        if r.status_code != 200:
            return []
        out = []
        for it in r.json().get("items", []):
            out.append({"name": it.get("name"), "kind": it.get("kind"), "nationality": it.get("nationality"), "ceased": bool(it.get("ceased_on")),
                        "notified_on": it.get("notified_on")})
        return out


def files():
    d = Path(config.DATA_DIR) / "property"
    return sorted(d.glob("*.csv")) if d.exists() else []
