"""E2 ingest parsers (mocked HTTP) and the Real Company API."""
import io
import json
import zipfile

import httpx
import pytest

from core.models import Entity, Identifier, Relation, SanctionMatch


def test_vies_valid_and_invalid(session):
    from ingest import vies

    def h(req):
        num = str(req.url).rsplit("/", 1)[-1]
        if num == "094019245":
            return httpx.Response(200, json={"isValid": True, "name": "ΟΡΓΑΝΙΣΜΟΣ ΤΗΛΕΠΙΚΟΙΝΩΝΙΩΝ ΤΗΣ ΕΛΛΑΔΟΣ ΑΕ",
                                             "address": "ΚΗΦΙΣΙΑΣ 99 15124 - ΜΑΡΟΥΣΙ", "userError": "VALID"})
        return httpx.Response(200, json={"isValid": False, "userError": "INVALID"})
    t = httpx.MockTransport(h)
    r = vies.check(session, "GR 094019245", transport=t)
    assert r["valid"] and r["vat"] == "EL094019245" and r["entity"].country == "GR"
    assert r["entity"].attrs["postcode"] == "15124"
    assert not vies.check(session, "EL000000000", transport=t)["valid"]
    assert vies.parse_vat("US123") is None


def test_companies_house_officers_and_psc(session, monkeypatch):
    from ingest import companies_house as ch
    monkeypatch.setenv("COMPANIES_HOUSE_KEY", "k")
    data = {
        "/company/01234567": {"company_name": "WIDGETS LTD", "date_of_creation": "2023-11-01", "company_status": "active",
                              "registered_office_address": {"address_line_1": "1 High St", "locality": "London", "postal_code": "EC1A 1BB"},
                              "sic_codes": ["41201"], "accounts": {"overdue": True}},
        "/company/01234567/officers": {"items": [{"name": "SMITH, John", "officer_role": "director", "appointed_on": "2023-11-01",
                                                  "date_of_birth": {"year": 1970, "month": 3},
                                                  "links": {"officer": {"appointments": "/officers/ABC123/appointments"}}}]},
        "/company/01234567/persons-with-significant-control": {"items": [
            {"kind": "corporate-entity-person-with-significant-control", "name": "OFFSHORE HOLDINGS LIMITED",
             "identification": {"country_registered": "British Virgin Islands", "registration_number": "1234"},
             "natures_of_control": ["ownership-of-shares-75-to-100-percent"], "notified_on": "2023-11-01"}]},
    }
    t = httpx.MockTransport(lambda req: httpx.Response(200, json=data[req.url.path]) if req.url.path in data else httpx.Response(404))
    e = ch.company(session, "01234567", transport=t)
    assert e.attrs["incorporation_date"] == "2023-11-01" and e.attrs["accounts_overdue"] is True
    rels = {(r.type, session.get(Entity, r.src_id).canonical_name, session.get(Entity, r.src_id).country)
            for r in session.query(Relation).filter_by(dst_id=e.id)}
    assert ("officer_of", "John Smith", "GB") in rels and ("owner_of", "OFFSHORE HOLDINGS LIMITED", "VG") in rels
    assert session.query(Identifier).filter_by(scheme="ch_officer", value="ABC123").count() == 1
    monkeypatch.delenv("COMPANIES_HOUSE_KEY")
    assert ch.company(session, "01234567", transport=t) is None  # skipped without a key


def test_gemi_company(session, monkeypatch):
    from ingest import gemi
    monkeypatch.setenv("GEMI_API_KEY", "k")
    co = {"arGemi": 121704001000, "afm": "094019245", "coNameEl": "ΟΡΓΑΝΙΣΜΟΣ ΤΗΛΕΠΙΚΟΙΝΩΝΙΩΝ ΤΗΣ ΕΛΛΑΔΟΣ Α.Ε.",
          "coNamesEn": ["HELLENIC TELECOMMUNICATIONS ORGANIZATION S.A."], "city": "ΜΑΡΟΥΣΙ", "street": "ΚΗΦΙΣΙΑΣ",
          "streetNumber": "99", "zipCode": "15124", "url": "https://www.cosmote.gr", "incorporationDate": "1949-01-01",
          "status": {"descr": "Ενεργή", "descrEn": "Active", "isActive": True},
          "activities": [{"activity": {"id": "61.10"}, "type": "Κύρια"}],
          "persons": [{"personName": "ΚΩΝΣΤΑΝΤΙΝΟΣ ΝΕΜΠΗΣ", "role": "Διευθύνων Σύμβουλος", "dtFrom": "2023-01-01"},
                      {"businessName": "DEUTSCHE TELEKOM AG", "role": "Μέτοχος", "percentage": "52"}]}
    t = httpx.MockTransport(lambda req: httpx.Response(200, json=co))
    e = gemi.by_gemi(session, 121704001000, transport=t)
    ids = {(i.scheme, i.value) for i in session.query(Identifier).filter_by(entity_id=e.id)}
    assert ("vat", "EL094019245") in ids and ("gemi", "121704001000") in ids
    assert e.attrs["activity_codes"] == ["KAD:61.10"] and e.attrs["status"] == "active"
    types = {(r.type, session.get(Entity, r.src_id).kind) for r in session.query(Relation).filter_by(dst_id=e.id)}
    assert types == {("officer_of", "person"), ("owner_of", "company")}


def test_icij_load_and_company_match(session):
    from core.resolve import upsert_entity
    from ingest import icij
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("nodes-entities.csv", "node_id,name,jurisdiction_description,country_codes,sourceID,incorporation_date\n"
                   "10001,BLUE LAGOON HOLDINGS LTD.,British Virgin Islands,VGB,Panama Papers,01-JAN-2005\n")
        z.writestr("nodes-officers.csv", "node_id,name,country_codes,sourceID\n20001,John Smith,GBR,Panama Papers\n")
        z.writestr("relationships.csv", "node_id_start,node_id_end,rel_type\n20001,10001,shareholder of\n")
    counts = icij.load(session, buf.getvalue())
    assert counts == {"entity": 1, "officer": 1, "edges": 1}
    co = upsert_entity(session, "company", "Blue Lagoon Holdings Ltd", "VG")
    m = icij.matches(session, co)
    assert m and m[0]["source"] == "Panama Papers" and m[0]["url"].endswith("/10001")
    person = upsert_entity(session, "person", "John Smith", "GB")
    assert icij.matches(session, person) == []  # never people on name alone


def test_opensanctions_needs_two_attributes(session):
    from core.resolve import upsert_entity
    from ingest.opensanctions import match_entity, upsert_entry
    upsert_entry(session, {"id": "os-1", "schema": "Company", "name": "Rosoboronexport", "countries": ["ru"],
                           "identifiers": ["1117746521452"], "topics": ["sanction"]})
    upsert_entry(session, {"id": "os-2", "schema": "Person", "name": "Ivan Petrov", "countries": ["ru"],
                           "birth_date": "1960-01-01", "topics": ["sanction"]})
    session.flush()
    ru = upsert_entity(session, "company", "ROSOBORONEXPORT", "RU")
    other = upsert_entity(session, "company", "Rosoboronexport", "GR")
    p1 = upsert_entity(session, "person", "Ivan Petrov", "RU", attrs={"dob": "1960-01-01"})
    p2 = upsert_entity(session, "person", "Ivan Petrov", "RU")
    assert [m.basis for m in match_entity(session, ru)] == [["name", "country"]]
    assert match_entity(session, other) == []       # name only (different country): no match
    assert match_entity(session, p1)[0].score == 0.8
    assert match_entity(session, p2) == []          # person, name only: never


def test_real_company_api_profile(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from core import db
    url = f"sqlite:///{tmp_path / 'rc.db'}"
    db.init_db(url)
    s = db.make_session(url)
    from tests.synthetic import build
    T = build(s)
    s.commit()
    from web import app as appmod
    from web.deps import get_session

    def _s():
        x = db.make_session(url)
        try:
            yield x
        finally:
            x.close()
    appmod.app.dependency_overrides[get_session] = _s
    import engines.company.lookup as lk
    monkeypatch.setattr(lk, "_live", lambda *a, **k: [])
    c = TestClient(appmod.app)
    r = c.get("/api/company/search", params={"q": "EL899000004"}).json()
    assert r["kind"] == "vat" and r["results"][0]["name"] == "Oikogeneiaki Kataskevi AE"
    cid = r["results"][0]["id"]
    p = c.get(f"/api/company/{cid}").json()
    assert p["contracts"]["count"] == 1 and p["registered"]["incorporated"] == "2018-01-01"
    assert any(x["name"] == "Maria Dimarchou" and x["relation"] == "officer" for x in p["people"])
    assert "dob" not in json.dumps(p["people"])
    assert c.get("/api/company/999999").status_code == 404
    assert "Real Company" in c.get(f"/company/{cid}").text
    appmod.app.dependency_overrides.clear()
