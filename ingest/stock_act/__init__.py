"""M10: US House STOCK Act periodic transaction reports (PTRs), trade by trade. Official clerk data:
annual index zip (financial-pdfs/<year>FD.zip) + each PTR PDF. Senate eFD is not scraped (click-through terms).
Owners are kept exactly as filed (self / spouse SP / joint JT / dependent DC): relatives' trades only where they are
part of the official disclosure (spec RC07)."""
import io
import logging
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime

from core.archive import archive_bytes
from core.models import Trade
from core.resolve import upsert_entity
from ingest.http import client, get

BASE = "https://disclosures-clerk.house.gov/public_disc"
log = logging.getLogger("ingest.stock_act")
OWNER = {"SP": "spouse", "JT": "joint", "DC": "dependent", "": "self"}
KIND = {"P": "purchase", "S": "sale", "S (partial)": "sale_partial", "E": "exchange"}
LINE = re.compile(r"(?:(SP|JT|DC)\s+)?(.+?)\s*\(([A-Z.\-]{1,8})\)\s*(?:\[[A-Z]{2}\])?\s+(P|S \(partial\)|S|E)\s+"
                  r"(\d{2}/\d{2}/\d{4})\s*(\d{2}/\d{2}/\d{4})\s*\$([\d,]+)\s*-\s*\$([\d,]+)", re.S)


def index(year, transport=None):
    with client(transport, timeout=120) as c:
        z = zipfile.ZipFile(io.BytesIO(get(c, f"{BASE}/financial-pdfs/{year}FD.zip", max_bytes=100_000_000).content))
    xml = z.read(next(n for n in z.namelist() if n.endswith(".xml")))
    out = []
    for m in ET.fromstring(xml).iter("Member"):
        g = {c.tag: (c.text or "").strip() for c in m}
        if g.get("FilingType") == "P":
            out.append(g)
    return out


NOISE = re.compile(r"^\s*(?:F S|S O|D|C|L|Filing ID|Description|Comments|Subholding Of)\s*:|^\s*(?:ID\s+Owner|Asset\s+Transaction|Type\s+Date|Gains\s*>|\$200\?|\* For the complete)|^\s*(?:Type|Date|Date Notification|Notification|Amount|Amount Cap\.|Cap\.|Gains\s*>?|\$200\?|Owner|Asset|Transaction|ID)\s*$", re.I)


def parse_ptr_text(text):
    """Rows of a House PTR. The text after each row (filing status 'F S:', account 'S O:', description 'D:') and the
    header block are dropped first, so each match holds only its own owner code and asset name."""
    lines = text.replace("\x00", "").splitlines()
    start = next((i + 1 for i, ln in enumerate(lines) if re.search(r"\bOwner\b.*\bAsset\b", ln)), 0)
    flat = "\n".join(ln for ln in lines[start:] if not NOISE.search(ln))
    flat = re.sub(r"[ \t]+", " ", flat)
    trades = []
    for m in LINE.finditer(flat):
        owner, asset, ticker, kind, tdate, ndate, lo, hi = m.groups()
        asset = " ".join(asset.split())
        lead = re.match(r"^(SP|JT|DC)\b\s*", asset)
        if lead and not owner:
            owner, asset = lead.group(1), asset[lead.end():]
        trades.append({"owner": OWNER.get(owner or "", "self"), "asset": asset.strip(" -")[-200:], "ticker": ticker,
                       "kind": KIND.get(kind, kind), "date": datetime.strptime(tdate, "%m/%d/%Y").date(),
                       "notified": datetime.strptime(ndate, "%m/%d/%Y").date(),
                       "min": float(lo.replace(",", "")), "max": float(hi.replace(",", ""))})
    return trades


def load_year(session, year, transport=None, limit=None):
    from pypdf import PdfReader
    n = 0
    rows = index(year, transport)[:limit] if limit else index(year, transport)
    with client(transport, timeout=60) as c:
        for g in rows:
            url = f"{BASE}/ptr-pdfs/{year}/{g['DocID']}.pdf"
            try:
                r = get(c, url, ok=(200, 404))
            except Exception as e:  # noqa: BLE001
                log.warning("ptr %s: %s", g["DocID"], e)
                continue
            if r.status_code != 200 or r.content[:4] != b"%PDF":
                continue
            doc = archive_bytes(session, r.content, url=url, source="stock_act", content_type="application/pdf")
            text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages)
            name = " ".join(x for x in (g.get("First"), g.get("Last")) if x)
            person = upsert_entity(session, "person", name, "US", attrs={"house_district": g.get("StateDst"), "public_figure": True},
                                   source_doc_id=doc.id)
            filed = datetime.strptime(g["FilingDate"], "%m/%d/%Y").date() if g.get("FilingDate") else None
            for i, t in enumerate(parse_ptr_text(text)):
                key = f"house-ptr:{g['DocID']}:{i}"
                if session.query(Trade).filter_by(source_key=key).first():
                    continue
                session.add(Trade(source_key=key, person_id=person.id, owner=t["owner"], date=t["date"], filed_date=filed,
                                  ticker=t["ticker"], asset=t["asset"], kind=t["kind"], amount_min=t["min"], amount_max=t["max"],
                                  source_doc_id=doc.id))
                n += 1
            session.flush()
    return n


# SIC code ranges (SEC EDGAR) -> the sector words used by events, bills and declarations (ingest.uk_parliament.SECTOR_WORDS)
SIC_SECTORS = [((100, 999), "agriculture"), ((1000, 1499), "energy"), ((1500, 1799), "construction"), ((2830, 2836), "health"),
               ((2911, 2999), "energy"), ((3570, 3579), "tech"), ((3660, 3679), "tech"), ((3720, 3729), "defence"),
               ((3760, 3769), "defence"), ((3480, 3489), "defence"), ((3840, 3851), "health"), ((4000, 4799), "transport"),
               ((4800, 4899), "media"), ((4900, 4991), "energy"), ((6000, 6411), "finance"), ((6500, 6799), "property"),
               ((7370, 7379), "tech"), ((8000, 8099), "health"), ((2700, 2799), "media"), ((7810, 7899), "media")]


def sic_sector(sic):
    try:
        n = int(sic)
    except (TypeError, ValueError):
        return None
    return next((sec for (lo, hi), sec in SIC_SECTORS if lo <= n <= hi), None)


def enrich_sectors(session, transport=None, limit=2000):
    """Sector for each traded ticker from its SEC SIC code (official, free; SEC rate limit respected)."""
    import time
    from ingest import sec_edgar
    tick = {t for (t,) in session.query(Trade.ticker).filter(Trade.sector.is_(None), Trade.ticker.isnot(None)).distinct().limit(limit)}
    if not tick:
        return 0
    tmap = sec_edgar.ticker_map(transport)
    done = 0
    with client(transport, headers={"User-Agent": sec_edgar._ua()}) as c:
        for t in sorted(tick):
            hit = tmap.get(t.upper().replace(".", "-"))
            if not hit:
                continue
            r = get(c, sec_edgar.SUB.format(cik=hit[0]), ok=(200, 404))
            time.sleep(0.12)
            if r.status_code != 200:
                continue
            sec = sic_sector(r.json().get("sic"))
            if sec:
                session.query(Trade).filter(Trade.ticker == t, Trade.sector.is_(None)).update({"sector": sec})
                done += 1
    session.flush()
    return done
