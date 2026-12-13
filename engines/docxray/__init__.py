"""O2 Doc X-ray: metadata from archived PDFs and Office files (author, company, software, created/modified dates,
tracked changes, hidden text). Never executes anything in the file."""
import io
import logging
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from core.archive import archive_url
from core.models import DocMeta, PublicDecision

log = logging.getLogger("o2")


def _pdf_date(s):
    m = re.match(r"D?:?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?", str(s or ""))
    if not m:
        return None
    parts = [int(x) if x else 1 for x in m.groups()[:3]] + [int(x) if x else 0 for x in m.groups()[3:]]
    try:
        return datetime(*parts)
    except ValueError:
        return None


def pdf_meta(data):
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data))
    info = r.metadata or {}
    out = {"author": info.get("/Author"), "creator_tool": info.get("/Creator"), "producer": info.get("/Producer"),
           "created": _pdf_date(info.get("/CreationDate")), "modified": _pdf_date(info.get("/ModDate")), "pages": len(r.pages),
           "company": info.get("/Company"), "raw": {k: str(v)[:300] for k, v in info.items()}}
    try:
        x = r.xmp_metadata
        if x is not None:
            out["raw"]["xmp_creator"] = [str(c) for c in (x.dc_creator or [])][:5]
            out["raw"]["xmp_tool"] = x.xmp_creator_tool
    except Exception:  # noqa: BLE001 - broken XMP is common
        pass
    return out


def office_meta(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    names = set(z.namelist())
    core = z.read("docProps/core.xml").decode("utf-8", "ignore") if "docProps/core.xml" in names else ""
    app = z.read("docProps/app.xml").decode("utf-8", "ignore") if "docProps/app.xml" in names else ""
    body = z.read("word/document.xml").decode("utf-8", "ignore") if "word/document.xml" in names else ""

    def tag(xml, t):
        m = re.search(rf"<(?:\w+:)?{t}[^>]*>([^<]*)</", xml)
        return m.group(1) if m else None

    def dt(s):
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None) if s else None
        except ValueError:
            return None
    return {"author": tag(core, "creator"), "company": tag(app, "Company"), "creator_tool": tag(app, "Application"),
            "producer": None, "created": dt(tag(core, "created")), "modified": dt(tag(core, "modified")),
            "pages": int(tag(app, "Pages")) if (tag(app, "Pages") or "").isdigit() else None,
            "has_tracked_changes": bool(re.search(r"<w:(ins|del)\b", body)), "has_hidden_text": "<w:vanish" in body,
            "raw": {"last_modified_by": tag(core, "lastModifiedBy"), "template": tag(app, "Template")}}


def extract(session, doc):
    if session.get(DocMeta, doc.id):
        return session.get(DocMeta, doc.id)
    data = Path(doc.archive_path).read_bytes()
    if data[:4] == b"%PDF":
        m = pdf_meta(data)
    elif data[:2] == b"PK":
        m = office_meta(data)
    else:
        return None
    row = DocMeta(doc_id=doc.id, **{k: m.get(k) for k in ("author", "creator_tool", "producer", "company", "created",
                                                          "modified", "pages", "has_tracked_changes", "has_hidden_text", "raw")})
    session.add(row)
    session.flush()
    return row


def fetch_and_extract(session, ada, transport=None):
    """Download the signed PDF of one Diavgeia decision into the archive, then extract metadata."""
    doc = archive_url(session, f"https://diavgeia.gov.gr/doc/{ada}", source="diavgeia-pdf", transport=transport)
    pdrow = session.get(PublicDecision, f"diavgeia:{ada}")
    if pdrow is not None:
        pdrow.fields = {**(pdrow.fields or {}), "pdf_doc_id": doc.id}
    return extract(session, doc)
