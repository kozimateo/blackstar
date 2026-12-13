"""M4 Silent Edits (E01, E02), backdating (E03) and O2 Doc X-ray (E05) with a mocked Diavgeia."""
import io
import json
import zipfile
from datetime import datetime

import httpx

from core.models import DecisionChange, DocMeta, Flag, PublicDecision
from core.pipeline import load_detectors
from detectors.base import run_detectors
from ingest import diavgeia


def _dec(ada, amount=37200.0, afm="801942380", version="v1", issue=1796162400000, published=1796293480681, status="PUBLISHED"):
    return {"ada": ada, "subject": "ΑΠΟΦΑΣΗ ΑΝΑΘΕΣΗΣ", "issueDate": issue, "publishTimestamp": published, "organizationId": "6247",
            "decisionTypeId": "Δ.1", "signerIds": ["1"], "versionId": version, "status": status,
            "extraFieldValues": {"person": [{"afm": afm, "afmCountry": "EL", "name": "ΥΠΗΡΕΣΙΕΣ ΥΠΟΣΤΗΡΙΞΗΣ ΑΕ"}],
                                 "awardAmount": {"amount": amount, "currency": "EUR"}, "cpv": ["66171000-9"]}}


ORG = {"uid": "6247", "label": "ΔΗΜΟΣ ΠΕΡΙΣΤΕΡΙΟΥ", "vatNumber": "090094082", "category": "MUNICIPALITY"}


def test_ingest_then_silent_edit_and_removal(session):
    live = {"A1": _dec("A1"), "A2": _dec("A2"), "A3": _dec("A3")}

    def h(req):
        p = req.url.path
        if p.endswith("/organizations/6247.json"):
            return httpx.Response(200, json=ORG)
        ada = p.rsplit("/", 1)[-1].removesuffix(".json")
        return httpx.Response(200, json=live[ada]) if ada in live else httpx.Response(404)
    t = httpx.MockTransport(h)
    with diavgeia.client(t) as c:
        for d in list(live.values()):
            diavgeia.handle(session, c, d)
    session.commit()
    assert session.query(PublicDecision).count() == 3
    # A1: amount silently changed (same version); A2: removed; A3: official new version with new amount
    live["A1"] = _dec("A1", amount=74400.0)
    del live["A2"]
    live["A3"] = _dec("A3", amount=40000.0, version="v2")
    from engines.silentedits import recheck
    out = recheck(session, rows=session.query(PublicDecision).all(), transport=t)
    assert out == {"checked": 3, "changed": 1, "removed": 1, "new_version": 1}
    ch = session.query(DecisionChange).filter_by(kind="fields_changed").one()
    assert ch.before["amount"] == 37200.0 and ch.after["amount"] == 74400.0 and ch.before_doc_id != ch.after_doc_id
    load_detectors()
    run_detectors(session, ids=["E01", "E02"])
    e01 = {f.refs["decision"]: f.strength for f in session.query(Flag).filter_by(detector_id="E01")}
    assert e01 == {"diavgeia:A1": 0.9, "diavgeia:A3": 0.4}
    assert session.query(Flag).filter_by(detector_id="E02").one().refs["decision"] == "diavgeia:A2"


def _pdf(author=None, company=None, created="D:20250301090000"):
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(200, 200)
    meta = {"/CreationDate": created}
    if author:
        meta["/Author"] = author
    if company:
        meta["/Company"] = company
    w.add_metadata(meta)
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def test_doc_xray_backdating_and_company_author(session):
    from engines.docxray import pdf_meta, office_meta
    m = pdf_meta(_pdf(author="Giorgos", company="ALFA CONSULTING ΜΟΝΟΠΡΟΣΩΠΗ ΙΚΕ"))
    assert m["company"].startswith("ALFA") and m["created"].year == 2025 and m["pages"] == 1
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("docProps/core.xml", "<cp:coreProperties><dc:creator>Nikos</dc:creator><cp:lastModifiedBy>Beta Lobby Ltd</cp:lastModifiedBy>"
                                        "<dcterms:created>2024-01-02T10:00:00Z</dcterms:created></cp:coreProperties>")
        f.writestr("docProps/app.xml", "<Properties><Company>Beta Lobby Ltd</Company><Application>Microsoft Office Word</Application></Properties>")
        f.writestr("word/document.xml", "<w:document><w:body><w:ins w:author='x'/><w:r><w:rPr><w:vanish/></w:rPr></w:r></w:body></w:document>")
    om = office_meta(z.getvalue())
    assert om["company"] == "Beta Lobby Ltd" and om["has_tracked_changes"] and om["has_hidden_text"]
    # decision dated 2024-12-01, published 2025-06-01, file created 2025-03-01 -> backdated; author is a company
    from core.archive import archive_bytes
    doc = archive_bytes(session, _pdf(company="ALFA CONSULTING ΜΟΝΟΠΡΟΣΩΠΗ ΙΚΕ"), url="https://diavgeia.gov.gr/doc/B1", source="diavgeia-pdf")
    from engines.docxray import extract
    extract(session, doc)
    session.add(PublicDecision(id="diavgeia:B1", source="diavgeia", dtype="Δ.1", issue_date=datetime(2024, 12, 1).date(),
                               published_at=datetime(2025, 6, 1), fields={"pdf_doc_id": doc.id}))
    session.flush()
    assert session.get(DocMeta, doc.id).company.startswith("ALFA")
    load_detectors()
    run_detectors(session, ids=["E03", "E05"])
    e03 = session.query(Flag).filter_by(detector_id="E03").one()
    assert e03.strength == 0.7 and "file was created" in e03.summary
    assert "ALFA CONSULTING" in session.query(Flag).filter_by(detector_id="E05").one().summary


def test_private_individuals_never_stored(session):
    """Payments to people without a legal form (salaries, allowances) are dropped; businesses kept."""
    pay = {"ada": "P1", "subject": "Χρηματικό Ένταλμα", "issueDate": 1796162400000, "organizationId": "6247", "decisionTypeId": "Β.2.2",
           "extraFieldValues": {"sponsor": [
               {"sponsorAFMName": {"afm": "114051143", "name": "ΚΛΑΨΗΣ ΑΝΤΩΝΙΟΣ ΒΑΣ."}, "expenseAmount": {"amount": 1639.83}},
               {"sponsorAFMName": {"afm": "800821989", "name": "KERGON ΤΕΧΝΙΚΗ ΑΕ"}, "expenseAmount": {"amount": 50000.0}}]}}
    t = httpx.MockTransport(lambda req: httpx.Response(200, json=ORG))
    with diavgeia.client(t) as c:
        diavgeia.handle(session, c, pay)
    from core.models import Entity, Payment
    names = {e.canonical_name for e in session.query(Entity)}
    assert "KERGON ΤΕΧΝΙΚΗ ΑΕ" in names and not any("ΚΛΑΨΗΣ" in n for n in names)
    assert session.query(Payment).count() == 1
    stored = json.dumps(session.query(PublicDecision).one().fields, ensure_ascii=False)
    assert "ΚΛΑΨΗΣ" not in stored and "114051143" not in stored
    from core.models import SourceDocument
    from pathlib import Path
    archived = Path(session.query(SourceDocument).filter_by(source="diavgeia").one().archive_path).read_text()
    assert "ΚΛΑΨΗΣ" not in archived and "114051143" not in archived and "KERGON" in archived
