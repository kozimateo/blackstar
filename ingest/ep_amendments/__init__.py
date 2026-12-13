"""European Parliament amendments for M1 Lobby Fingerprint, from the EP Open Data API v2.
The API does not publish plenary/committee amendment lists, so we read the documents that carry amendment text:
plenary reports (A-*), committee draft reports (*-PR-*) and opinions (*-AD-*). Each "Amendment N" block becomes a
TextDoc. Authors: 'Tabled by' names, else the rapporteur named on the document; attributed to an MEP only when exactly
one MEP in our records has that exact name (attribution of a public act, never a merge of records)."""
import logging
import re
from datetime import date

from core.archive import archive_bytes
from core.models import Entity, Identifier, TextDoc
from ingest.http import client, get
from ingest.textutil import doc_text

API = "https://data.europarl.europa.eu/api/v2"
BASE = "https://data.europarl.europa.eu/"
log = logging.getLogger("ingest.ep_amendments")
SPLIT = re.compile(r"\n\s*Amendment\s+(\d+)\s*\n")
TABLED = re.compile(r"(?:Tabled by|on behalf of the)\s+([^\n]+)", re.I)
PROC = re.compile(r"\b(\d{4}/\d{4}\([A-Z]{3}\))")
RAPP = re.compile(r"(?:Rapporteurs?|Rapporteur for the opinion)\s*:\s*([^()\-–]+)", re.I)


AM_TAG = re.compile(r"<Amend>\s*Amendment\s*<NumAm>\s*(\d+)\s*</NumAm>", re.I)
PSEUDO = re.compile(r"</?(?:Amend|NumAm|DocAmend|Article|RepeatBlock-By|Members|AuNomDe|ColumnHeading|Original|OptDel|OptDelPrev|TitreJust)[^>]*>", re.I)


def docx_amendment_text(data):
    """Amendment text from an EP .docx: in each two-column table row keep only the right-hand (amended) column, drop
    'Text proposed by the Commission'; keep justifications. Returns text with 'Amendment N' markers on their own line."""
    import html
    import io
    import zipfile
    xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf8", "replace")
    out, orig = [], []
    pos = 0
    for m in re.finditer(r"<w:tbl>.*?</w:tbl>", xml, re.S):
        out.append(_paras(xml[pos:m.start()]))
        for row in re.findall(r"<w:tr[ >].*?</w:tr>", m.group(0), re.S):
            cells = re.findall(r"<w:tc>.*?</w:tc>", row, re.S)
            keep = cells[-1:] if len(cells) == 2 else cells
            if len(cells) == 2:
                orig.append(html.unescape(_paras(cells[0])))
            out.append(" ".join(_paras(c) for c in keep))
        pos = m.end()
    out.append(_paras(xml[pos:]))
    docx_amendment_text.original = PSEUDO.sub(" ", "\n".join(orig))
    t = html.unescape("\n".join(out))
    t = AM_TAG.sub(lambda m: f"\nAmendment {m.group(1)}\n", t)
    t = PSEUDO.sub(" ", t)
    t = re.sub(r"(?m)^\s*(Text proposed by the Commission|Amendment)\s*$(?!\s*\d)", "", t)
    return t


def _paras(x):
    return "\n".join(re.sub(r"<[^>]+>", "", p) for p in re.findall(r"<w:p[ >].*?</w:p>", x, re.S))


def split_amendments(text, rapporteur=None):
    parts = SPLIT.split("\n" + text)
    out = []
    for i in range(1, len(parts) - 1, 2):
        body = parts[i + 1]
        tab = TABLED.search(body[:600]) or TABLED.search(text[:3000])
        out.append({"number": int(parts[i]), "text": body.strip()[:20000],
                    "tabled_by": tab.group(1).strip() if tab else rapporteur})
    return out


def _mep_ids(session, names):
    out = []
    for n in re.split(r",|\band\b", names or ""):
        n = re.sub(r"\s+", " ", n).strip(" .")
        if len(n) < 5:
            continue
        hits = session.query(Entity.id).join(Identifier, Identifier.entity_id == Entity.id) \
            .filter(Identifier.scheme == "ep_mep", Entity.canonical_name.ilike(n)).all()
        if len({h for (h,) in hits}) == 1:
            out.append(hits[0][0])
    return out


def documents(year, transport=None, limit=200, offset=0):
    with client(transport, timeout=60) as c:
        j = get(c, f"{API}/plenary-documents", params={"format": "application/ld+json", "year": year, "limit": limit,
                                                         "offset": offset, "work-type": "AMENDMENT_LIST"}).json()
    return j.get("data") or []


def load_document(session, ident, transport=None, lang="en"):
    kind = "plenary-documents" if ident.startswith("A-") else "committee-documents"
    with client(transport, timeout=90) as c:
        meta = get(c, f"{API}/{kind}/{ident}", params={"format": "application/ld+json"}).json()["data"][0]
        expr = next((e for e in meta.get("is_realized_by") or [] if e["id"].endswith(f"/{lang}")), None)
        if not expr:
            return 0
        man = next((m for m in expr.get("is_embodied_by") or [] if m["id"].endswith("/docx")), None) or \
            next((m for m in expr.get("is_embodied_by") or [] if m["id"].endswith("/pdf")), None)
        if not man:
            return 0
        url = BASE + man["is_exemplified_by"]
        r = get(c, url, max_bytes=30_000_000)
    doc = archive_bytes(session, r.content, url=url, source="ep_amendments")
    text = docx_amendment_text(r.content) if r.content[:2] == b"PK" else doc_text(r.content, max_chars=5_000_000)
    title = (expr.get("title") or {}).get(lang)
    alt = " ".join((expr.get("title_alternative") or {}).values())
    proc = PROC.search(alt or title or "")
    d = date.fromisoformat(meta["document_date"]) if meta.get("document_date") else None
    n = 0
    original = getattr(docx_amendment_text, "original", "") if r.content[:2] == b"PK" else ""
    if original.strip() and not session.query(TextDoc).filter_by(source_key=f"ep-orig:{ident}").first():
        # the 'Text proposed by the Commission' column: masked as boilerplate, so lobbies quoting the proposal don't count
        session.add(TextDoc(source_key=f"ep-orig:{ident}", kind="original", ref=proc.group(1) if proc else ident,
                            title=f"Commission text quoted in {ident}", date=d, lang=lang, text=original[:5_000_000], url=url,
                            source_doc_id=doc.id))
    rap = RAPP.search(alt or "") or RAPP.search(text[:5000])
    for a in split_amendments(text, rapporteur=rap.group(1).strip() if rap else None):
        key = f"ep-am:{ident}:{a['number']}"
        if session.query(TextDoc).filter_by(source_key=key).first():
            continue
        session.add(TextDoc(source_key=key, kind="amendment", ref=proc.group(1) if proc else ident, title=f"Amendment {a['number']} ({ident})",
                            date=d, author_ids=_mep_ids(session, a["tabled_by"]), lang=lang, text=a["text"], url=url, source_doc_id=doc.id))
        n += 1
    session.flush()
    return n
