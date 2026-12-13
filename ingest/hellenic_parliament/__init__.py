"""Hellenic Parliament (hellenicparliament.gr): official MP list and the asset-declaration (πόθεν έσχες) PDF index.

The site sits behind Akamai, which refuses cloud/datacenter IPs (403 from the dev sandbox). If it also refuses the
Oracle server, this source is skipped and logged; MPs still come from Wikidata P39. We never try to get around the block.

Declarations: each PDF link on the index page is attributed to an MP only when its link text matches exactly one
current MP in Power Map (attribution of a public document, never a record merge); unmatched files are listed for review."""
import logging
import re
from datetime import date
from html import unescape
from urllib.parse import urljoin

from core.models import Entity, Position
from core.normalize import name_native
from ingest.declarations_gr import load_pdf
from ingest.http import client, get

BASE = "https://www.hellenicparliament.gr"
MEMBERS = BASE + "/Vouleftes/Ana-Koinovouleftiki-Omada/"
DECLARATIONS = BASE + "/Organosi-kai-Leitourgia/epitropi-elegxou-ton-oikonomikon-ton-komaton-kai-ton-vouleftwn/Diloseis-Periousiakis-Katastasis2/"
log = logging.getLogger("ingest.hellenic_parliament")
LINK = re.compile(r'<a[^>]+href="([^"]+\.pdf)"[^>]*>(.*?)</a>', re.I | re.S)
YEAR = re.compile(r"(20\d\d)")


def pdf_links(html, base=DECLARATIONS):
    out = []
    for href, label in LINK.findall(html):
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(label))).strip()
        y = YEAR.search(text) or YEAR.search(href)
        out.append({"url": urljoin(base, href), "label": text, "year": int(y.group(1)) if y else None})
    return out


def _mps(session):
    rows = session.query(Entity).join(Position, Position.person_id == Entity.id) \
        .filter(Position.role.ilike("%Βουλ%") | Position.role.ilike("%Hellenic Parliament%")).all()
    by = {}
    for e in rows:
        by.setdefault(name_native(e.canonical_name), set()).add(e.cluster_id)
    return by


def load_declarations(session, transport=None, years=None, limit=None):
    try:
        with client(transport, timeout=60) as c:
            html = get(c, DECLARATIONS).text
    except Exception as e:  # noqa: BLE001
        log.warning("hellenic parliament declarations index unavailable (%s): skipped", e)
        return {"loaded": 0, "unmatched": [], "skipped": str(e)[:120]}
    mps = _mps(session)
    loaded, unmatched = 0, []
    for ln in pdf_links(html)[:limit]:
        if years and ln["year"] not in years:
            continue
        hits = mps.get(name_native(re.sub(r"\b20\d\d\b", "", ln["label"]).strip(" -–")), set())
        if len(hits) != 1:
            unmatched.append(ln)
            continue
        person = session.query(Entity).filter_by(cluster_id=next(iter(hits))).order_by(Entity.id).first()
        try:
            load_pdf(session, person, ln["year"] or date.today().year - 1, ln["url"], transport=transport)
            loaded += 1
        except Exception as e:  # noqa: BLE001
            log.info("declaration %s: %s", ln["url"], e)
    return {"loaded": loaded, "unmatched": unmatched[:200]}
