"""Plain text from PDF / DOCX / HTML bytes (no scripts run, sizes capped by the caller)."""
import io
import re
import zipfile


def clean(t):
    """Postgres text can't hold NUL; also drop other C0 controls except tab/newline."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", t or "")


def doc_text(data, max_chars=400_000):
    return clean(_doc_text(data, max_chars))


def _doc_text(data, max_chars):
    if not data:
        return ""
    if data[:4] == b"%PDF":
        from pypdf import PdfReader
        out = []
        for p in PdfReader(io.BytesIO(data)).pages[:300]:
            out.append(p.extract_text() or "")
            if sum(map(len, out)) > max_chars:
                break
        return "\n".join(out)[:max_chars]
    if data[:2] == b"PK":
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
            xml = z.read("word/document.xml").decode("utf8", "replace")
        except (KeyError, zipfile.BadZipFile):
            return ""
        xml = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", "", xml)[:max_chars]
    t = data[:2_000_000].decode("utf8", "replace")
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
    return re.sub(r"\s+\n", "\n", re.sub(r"<[^>]+>", " ", t))[:max_chars]
