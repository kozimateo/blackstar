"""Greek asset declarations (πόθεν έσχες), published as PDFs by the Hellenic Parliament's audit committee.
Parser (beta): reads text PDFs, pulls declared income and asset totals, and the declared spouse/relatives section.
Relatives' names are stored for M11 but hidden on public pages until a reviewer approves (two-person rule)."""
import io
import re

from core.archive import archive_url
from core.models import Declaration, Relation
from core.resolve import upsert_entity

MONEY = r"(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*(?:€|ευρώ|EUR)"
INCOME = re.compile(r"(?:συνολικ[όο] |καθαρ[όο] )?εισ[όο]δημα[^\d€]{0,80}" + MONEY, re.I)
DEPOSIT = re.compile(r"(?:καταθ[έε]σεις|υπ[όο]λοιπο)[^\d€]{0,80}" + MONEY, re.I)
SPOUSE = re.compile(r"(?i:σ[ύυ]ζυγος|συμβ[ίι]ος)\s*[:\-]?\s*([Α-ΩΆΈΉΊΌΎΏ][Α-Ωα-ωάέήίόύώϊϋΐΰ]+(?:\s+[Α-ΩΆΈΉΊΌΎΏ][Α-Ωα-ωάέήίόύώϊϋΐΰ]+){1,3})")


def _num(s):
    return float(s.replace(".", "").replace(",", "."))


def parse_text(text):
    inc = [_num(m.group(1)) for m in INCOME.finditer(text)]
    dep = [_num(m.group(1)) for m in DEPOSIT.finditer(text)]
    sp = SPOUSE.search(text)
    return {"income": max(inc) if inc else None, "deposits": round(sum(dep), 2) if dep else None,
            "spouse": " ".join(sp.group(1).split()) if sp else None}


def load_pdf(session, person, year, url, filed_date=None, transport=None):
    from pypdf import PdfReader
    doc = archive_url(session, url, source="declarations_gr", transport=transport)
    from pathlib import Path
    text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(Path(doc.archive_path).read_bytes())).pages)
    d = parse_text(text)
    row = session.query(Declaration).filter_by(person_id=person.id, year=year).first() or Declaration(person_id=person.id, year=year)
    row.income, row.assets, row.filed_date, row.source_doc_id = d["income"], d["deposits"], filed_date, doc.id
    row.interests = {**(row.interests or {}), "parser": "beta", "relatives": [d["spouse"]] if d["spouse"] else []}
    session.add(row)
    if d["spouse"]:
        rel = upsert_entity(session, "person", d["spouse"], "GR", attrs={"declared_relative": True, "hidden_until_reviewed": True},
                            source_doc_id=doc.id)
        if not session.query(Relation).filter_by(src_id=rel.id, dst_id=person.id, type="declared_relative_of").first():
            session.add(Relation(src_id=rel.id, dst_id=person.id, type="declared_relative_of", source_doc_id=doc.id,
                                 attrs={"relation": "spouse", "declared_in": year, "reviewed": False}))
    session.flush()
    return row
