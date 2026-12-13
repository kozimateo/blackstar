"""Phase 8 (OSINT toolkit, front door, public site), offline: O1 Infra X-ray, O3 Media Ownership, O4 Court & Gazette
Watch, O5 Crypto Trail, O8 Image & Video Lab, O9 Place Time Machine, O10 Unified Search + Graph, public site, leads."""
import io
from datetime import date, datetime

import httpx
import pytest

from core.models import (Camera, Case, Contract, CryptoAddress, Entity, Flag, GazetteNotice, InfraSnapshot, Position, ProjectSite, Relation,
                         Reviewer, SourceDocument, Watchlist)


def _load():
    from core.pipeline import load_detectors
    load_detectors()


# ---------------------------------------------------------------- O1
def test_trackers_and_domains():
    from engines.infra import norm_domain, trackers
    html = ('<script>gtag("config","G-AB12CD34EF");</script><script src="https://www.googletagmanager.com/gtm.js?id=GTM-ABC123"></script>'
            ' data-ad-client="ca-pub-1234567890123456" fbq("init", "123456789012345"); ym(12345678, "init")')
    t = trackers(html)
    assert {"ga4:G-AB12CD34EF", "gtm:GTM-ABC123", "adsense:pub-1234567890123456", "fbpixel:123456789012345", "yandex:12345678"} <= set(t)
    assert norm_domain("https://www.Example.com/path") == "example.com"


def test_infra_clusters(session):
    from engines import infra
    now = datetime(2026, 12, 1)
    rows = [("shop-a.com", ["ga4:G-SAME000001"], ["104.21.1.1"], ["ns1.cloudflare.com"], ["shop-a.com"]),
            ("shop-b.net", ["ga4:G-SAME000001"], ["104.21.1.1"], ["ns1.cloudflare.com"], ["shop-b.net"]),
            ("shop-c.org", [], ["203.0.113.7"], ["ns1.private-dns.example"], ["shop-c.org", "shop-b.net"]),
            ("news-x.gr", ["ga4:G-OTHER00001"], ["104.21.1.1"], ["ns1.cloudflare.com"], ["news-x.gr"])]
    for d, tr, ip, ns, certs in rows:
        session.add(InfraSnapshot(domain=d, at=now, trackers=tr, ips=ip, ns=ns, cert_names=certs))
    for i in range(30):   # a CDN address shared by 30 unrelated sites
        session.add(InfraSnapshot(domain=f"site{i}.com", at=now, trackers=[], ips=["104.21.1.1"], ns=[], cert_names=[]))
    session.flush()
    cl = infra.clusters(session)
    assert len(cl) == 1 and cl[0]["domains"] == ["shop-a.com", "shop-b.net", "shop-c.org"]
    assert "news-x.gr" not in cl[0]["domains"]          # same CDN address only: not the same operator
    sig = {s["kind"] for e in cl[0]["links"] for s in e["signals"]}
    assert {"tracker", "cert"} <= sig


def test_infra_platform_ips_and_parking_ignored(session):
    from engines import infra
    now = datetime(2026, 12, 1)
    for d in ("blog-one.gr", "blog-two.gr"):   # two unrelated Google-hosted sites on a parking nameserver
        session.add(InfraSnapshot(domain=d, at=now, trackers=[], ips=["216.239.32.21", "216.239.34.21"], ns=["ns1.dns-parking.com"], cert_names=[]))
    session.flush()
    assert infra.clusters(session) == []
    assert infra.INNOCENT and infra.SHARED_IPS.match("151.101.1.1") and not infra.SHARED_IPS.match("88.99.173.229")


# ---------------------------------------------------------------- O3
def test_media_ownership(session):
    from engines import media
    out = Entity(kind="company", canonical_name="Daily Paper", country="GR", attrs={"media": True, "media_type": "newspaper"})
    own = Entity(kind="company", canonical_name="Holding SA", country="GR")
    top = Entity(kind="person", canonical_name="A Businessman")
    sub = Entity(kind="company", canonical_name="Builder SA", country="GR")
    off = Entity(kind="person", canonical_name="A Minister")
    session.add_all([out, own, top, sub, off])
    session.flush()
    for e in (out, own, top, sub, off):
        e.cluster_id = e.id
    doc = SourceDocument(url="https://www.wikidata.org/x", source="wikidata")
    session.add(doc)
    session.flush()
    session.add_all([Relation(src_id=own.id, dst_id=out.id, type="owner_of", source_doc_id=doc.id), Relation(src_id=top.id, dst_id=own.id, type="owner_of", source_doc_id=doc.id),
                     Relation(src_id=own.id, dst_id=sub.id, type="owner_of", source_doc_id=doc.id), Relation(src_id=top.id, dst_id=off.id, type="associate_of", source_doc_id=doc.id),
                     Contract(source_key="c1", title="Road", supplier_id=sub.id, value_eur=2e6, country="GR"), Position(person_id=off.id, role="Minister")])
    session.flush()
    r = media.outlet_report(session, out)
    assert [o["name"] for o in r["owners"][0]] == ["Holding SA", "A Businessman"]
    assert r["contracts"] == {"count": 1, "value_eur": 2000000} and r["links_to_officials"]
    assert media.outlets(session)[0]["owners"] == ["Holding SA"]
    assert media.outlets(session)[0]["owner_kinds"] == ["company"]


# ---------------------------------------------------------------- O4
def test_gazette_corporate_only_and_match(session, monkeypatch):
    from engines import gazette
    feed = {"entry": [{"id": "https://www.thegazette.co.uk/id/notice/1", "f:notice-code": "2410", "title": "ACME BUILDERS LIMITED", "updated": "2026-11-30T10:00:00Z"},
                      {"id": "https://www.thegazette.co.uk/id/notice/2", "f:notice-code": "2503", "title": "John Private", "updated": "2026-11-30T10:00:00Z"},
                      {"id": "https://www.thegazette.co.uk/id/notice/3", "f:notice-code": "2903", "title": "Jane Deceased", "updated": "2026-11-30T10:00:00Z"}]}
    t = httpx.MockTransport(lambda r: httpx.Response(200, json=feed if r.url.params.get("results-page") == "1" else {"entry": []}))
    assert gazette.sync_gazette(session, pages=2, transport=t) == 1
    g = session.query(GazetteNotice).one()
    assert g.kind == "winding-up petition" and g.title == "ACME BUILDERS LIMITED"
    e = Entity(kind="company", canonical_name="Acme Builders Ltd", country="GB")
    session.add(e)
    session.flush()
    assert gazette.match(session) == 1 and g.entity_ids == [e.id]
    sent = []
    monkeypatch.setattr("core.alerts.Channels.webhook", lambda self, url, payload: (sent.append(payload) or True, "ok"))
    session.add(Watchlist(owner="kozi", kind="entity", value=str(e.id), channels={"webhook": "https://example.org/hook"}, triggers=["gazette_notice"]))
    session.flush()
    assert gazette.alerts(session, [g]) == 1 and "ACME" in sent[0]["text"]


# ---------------------------------------------------------------- O5
SDN = b"""<?xml version="1.0"?><sdnList xmlns="http://tempuri.org/sdnList.xsd"><sdnEntry><uid>1</uid><lastName>BAD ACTOR</lastName>
<programList><program>CYBER2</program></programList><idList><id><idType>Digital Currency Address - XBT</idType><idNumber>1BadBadBadBadBadBadBadBadBadBadBad1</idNumber></id>
<id><idType>Digital Currency Address - ETH</idType><idNumber>0xAAAAaaaaAAAAaaaaAAAAaaaaAAAAaaaaAAAAaaaa</idNumber></id><id><idType>Passport</idType><idNumber>X1</idNumber></id></idList></sdnEntry>
<sdnEntry><uid>2</uid><lastName>BLENDER.IO</lastName><idList><id><idType>Digital Currency Address - XBT</idType><idNumber>3Mixer1Mixer1Mixer1Mixer1Mixer1Mix</idNumber></id></idList></sdnEntry></sdnList>"""


def test_crypto_ofac_and_exposure(session, monkeypatch):
    from engines import crypto
    t = httpx.MockTransport(lambda r: httpx.Response(200, content=SDN))
    assert crypto.sync_ofac(session, transport=t) == 3
    cats = {a.address: (a.chain, a.category) for a in session.query(CryptoAddress)}
    assert cats["0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"] == ("eth", "sanctioned") and cats["3Mixer1Mixer1Mixer1Mixer1Mixer1Mix"][1] == "mixer"
    with pytest.raises(ValueError):
        crypto.add_watched(session, "0x" + "b" * 40, "Party X donations", "http://insecure.example")
    w = crypto.add_watched(session, "0x" + "b" * 40, "Party X donations", "https://partyx.example/donate")
    graph = {"0x" + "b" * 40: [("0x" + "c" * 40, "in", 5.0, "tx1", 1)], "0x" + "c" * 40: [("0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "in", 9.0, "tx0", 0)]}
    monkeypatch.setattr(crypto, "counterparties", lambda a, transport=None, limit=50: graph.get(a, []))
    monkeypatch.setattr("time.sleep", lambda s: None)
    r = crypto.exposure(session, w.address)
    assert r["paths"] and r["paths"][0]["hops"] == 2 and r["paths"][0]["label"] == "BAD ACTOR"
    crypto.check_watched(session)
    _load()
    from detectors.base import run_detectors
    assert run_detectors(session, ids=["CR04"])["CR04"] == 1


# ---------------------------------------------------------------- O8
def _jpeg(software=None, size=(320, 240)):
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(1)
    im = Image.fromarray(rng.integers(0, 255, (24, 32, 3)).astype("uint8")).resize(size)
    b = io.BytesIO()
    ex = im.getexif()
    if software:
        ex[0x0131] = software
    im.save(b, "JPEG", quality=92, exif=ex)
    return b.getvalue()


def test_imagelab(session, monkeypatch):
    from engines import imagelab
    r = imagelab.analyse(session, _jpeg("Adobe Photoshop 25.0"), "a.jpg")
    assert r["verdict"] == "signs of editing or reuse" and r["ela"]["heatmap"].startswith("data:image/png;base64,") and r["jpeg_quality"] >= 85
    r = imagelab.analyse(session, _jpeg("Midjourney v6"), "b.jpg")
    assert r["verdict"] == "likely AI-generated"
    r = imagelab.analyse(session, _jpeg(), "c.jpg")
    assert r["verdict"] in ("unclear", "no signs of manipulation found") and r["reverse_search"]


# ---------------------------------------------------------------- O9
def test_place_everything(session):
    from engines import placetm
    session.add_all([ProjectSite(name="School extension", lat=38.0003, lon=23.7003, funded_amount=1.2e6),
                     ProjectSite(name="Far away", lat=39.0, lon=22.0),
                     Camera(source="t", source_id="1", lat=38.01, lon=23.71, kind="image", url="https://x.gov/a.jpg", status="live")])
    session.flush()
    e = placetm.everything(session, 38.0, 23.7)
    assert [p["name"] for p in e["projects"]] == ["School extension"] and e["projects"][0]["distance_m"] < 60
    assert len(e["cameras"]) == 1


# ---------------------------------------------------------------- O10
def test_search_kinds_and_scope():
    from engines.search import kind_of
    assert kind_of("37.97, 23.72") == "coordinate"
    assert kind_of("example.com") == "domain"
    assert kind_of("IMO 9123456") == "imo"
    assert kind_of("0x" + "a" * 40) == "wallet"
    assert kind_of("someone@mail.com") == "refused" and kind_of("@handle") == "refused" and kind_of("+30 210 1234567") == "refused"
    assert kind_of("Ministry of Health") == "text"


def test_search_graph_explain_people_hidden(session, monkeypatch):
    from engines import search
    co = Entity(kind="company", canonical_name="Alpha Construction SA", country="GR")
    pb = Entity(kind="public_body", canonical_name="Municipality of Alpha", country="GR")
    pe = Entity(kind="person", canonical_name="Alpha Mayor")
    session.add_all([co, pb, pe])
    session.flush()
    for e in (co, pb, pe):
        e.cluster_id = e.id
    doc = SourceDocument(url="https://diavgeia.gov.gr/doc/1", source="diavgeia")
    session.add(doc)
    session.flush()
    session.add_all([Relation(src_id=pe.id, dst_id=co.id, type="officer_of", source_doc_id=doc.id),
                     Contract(source_key="k", title="Alpha road works", buyer_id=pb.id, supplier_id=co.id, value_eur=5e5, country="GR"),
                     Relation(src_id=co.id, dst_id=pb.id, type="supplier_to", source_doc_id=doc.id)])
    session.flush()
    monkeypatch.setattr(search, "_people_public", lambda: False)
    r = search.search(session, "Alpha")
    types = {g["type"] for g in r["groups"]}
    assert {"entity", "contract"} <= types
    names = [i["title"] for g in r["groups"] if g["type"] == "entity" for i in g["items"]]
    assert "Alpha Mayor" not in names and "Alpha Construction SA" in names
    assert "Alpha Mayor" in [i["title"] for g in search.search(session, "Alpha", viewer="reviewer")["groups"] if g["type"] == "entity" for i in g["items"]]
    g = search.graph(session, co.id)
    assert all(n["kind"] != "person" for n in g["nodes"]) and g["edges"][0]["source"]["url"].startswith("https://diavgeia")
    paths = search.explain(session, co.id, pb.id, viewer="reviewer")
    assert paths and paths[0][0]["source"]["source"] == "diavgeia"
    assert search.search(session, "x@y.com")["note"].startswith("We don't look up")


# ---------------------------------------------------------------- public site + leads
def _cases(session):
    f = Flag(detector_id="F01", detector_version="1", family="F", fingerprint="p", entity_ids=[], refs={}, strength=0.5, summary="price far above", metrics={})
    session.add(f)
    session.flush()
    pub = Case(entity_ids=[], flag_ids=[f.id], tier="high", status="published", summary="Overpriced roads", families=["F"], score=0.7)
    conf = Case(entity_ids=[], flag_ids=[f.id], tier="medium", status="confirmed", summary="Lead for journalists", families=["F"], score=0.5)
    new = Case(entity_ids=[], flag_ids=[f.id], tier="low", status="new", summary="Unreviewed", families=["F"], score=0.2)
    session.add_all([pub, conf, new])
    session.flush()
    return pub, conf, new


def test_public_site_and_leads(session):
    from engines import publicsite
    pub, conf, new = _cases(session)
    assert [c["id"] for c in publicsite.published(session)] == [pub.id]
    assert publicsite.case_public(session, new.id) is None and publicsite.case_public(session, pub.id)["checks"][0]["innocent_explanations"]
    assert [x["id"] for x in publicsite.leads(session)] == [conf.id]
    publicsite.claim(session, conf.id, "reporter")
    assert publicsite.leads(session)[0]["claimed_by"] == ["reporter"]
    with pytest.raises(ValueError):
        publicsite.claim(session, new.id, "reporter")
    st = publicsite.stats(session)
    assert st["cases_published"] == 1 and st["flags"] == 1
    assert any(a["area"] == "Fair Price" for a in publicsite.methods())


def test_front_door_api(tmp_path):
    from fastapi.testclient import TestClient
    from core import db
    from web import app as appmod
    from web.auth import hash_token
    from web.deps import get_session
    url = f"sqlite:///{tmp_path / 'p8.db'}"
    db.init_db(url)
    s = db.make_session(url)
    pub, conf, new = _cases(s)
    s.add_all([Reviewer(name="journo", token_hash=hash_token("jtok"), role="journalist"), Reviewer(name="rev", token_hash=hash_token("rtok"), role="reviewer")])
    s.add(Entity(kind="company", canonical_name="Beta Media SA", country="GR", attrs={"media": True, "media_type": "newspaper"}))
    s.flush()
    owner = Entity(kind="person", canonical_name="Private Owner")
    s.add(owner)
    s.flush()
    s.add(Relation(src_id=owner.id, dst_id=s.query(Entity).filter_by(canonical_name="Beta Media SA").one().id, type="owner_of"))
    s.commit()

    def _s():
        x = db.make_session(url)
        try:
            yield x
        finally:
            x.close()
    appmod.app.dependency_overrides[get_session] = _s
    c = TestClient(appmod.app)
    try:
        for p in ("/", "/search", "/cases", f"/cases/{pub.id}", "/methods", "/corrections", "/leads", "/tools/infra", "/tools/media", "/tools/courts",
                  "/tools/crypto", "/tools/image-lab", "/tools/place"):
            assert c.get(p).status_code == 200, p
        assert c.get("/api/public/cases").json()["cases"][0]["id"] == pub.id
        assert c.get(f"/api/public/cases/{new.id}").status_code == 404
        assert c.get("/api/search", params={"q": "someone@example.com"}).json()["kind"] == "refused"
        assert c.get("/api/search", params={"q": "Beta"}).json()["groups"][0]["items"][0]["title"] == "Beta Media SA"
        assert c.get("/api/media/outlets").json()["outlets"][0]["name"] == "Beta Media SA"
        assert c.get("/api/media/outlets").json()["outlets"][0]["owners"] == ["a person (named for reviewers)"]
        assert c.get("/api/media/outlets", headers={"authorization": "Bearer rtok"}).json()["outlets"][0]["owners"] == ["Private Owner"]
        assert c.get("/api/leads").status_code == 401
        j = {"authorization": "Bearer jtok"}
        assert [x["id"] for x in c.get("/api/leads", headers=j).json()["leads"]] == [conf.id]
        assert c.post(f"/api/leads/{conf.id}/claim", headers=j, json={}).json()["ok"]
        assert c.post(f"/api/review/case/{conf.id}/action", headers=j, json={"action": "publish"}).status_code == 403
        assert c.get("/api/review/queue", headers=j).status_code == 403
        assert c.get(f"/api/review/case/{new.id}", headers=j).status_code == 404
        assert c.get(f"/api/review/case/{conf.id}", headers=j).status_code == 200
        assert c.post("/api/public/correction", json={"kind": "reply", "case_id": pub.id, "message": "This contract included bridges."}).json()["ok"]
        assert c.post("/api/crypto/watch", headers=j, json={"address": "0x" + "1" * 40, "label": "x", "source_url": "https://a.example"}).status_code == 403
        assert c.get("/api/crypto/check", params={"address": "not-a-wallet"}).status_code == 400
        assert c.get("/api/place", params={"lat": 120, "lon": 0}).status_code == 400
    finally:
        appmod.app.dependency_overrides.clear()
    assert date and Position and Watchlist
