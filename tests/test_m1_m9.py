"""M1 Lobby Fingerprint (L01/L02) and M9 Social Watch (ingest + SM01/SM03/SM12) on small planted fixtures."""
import json
from datetime import date, datetime

import httpx

from core.models import AdRecord, Contract, Entity, Flag, LobbyMeeting, Position, Relation, SocialAccount, SocialPost, TextDoc, Tender
from core.resolve import upsert_entity
from detectors.base import run_detectors
from engines import lobbyprint as lp

LOBBY = ("Member States shall ensure that operators of essential digital infrastructure may rely on certification schemes "
         "developed by recognised industry bodies as sufficient proof of compliance with the security requirements laid down "
         "in this Article and shall not impose additional national audits on such operators during the transition period. "
         "We also ask the Commission to consider the costs for small firms.")
AMEND = ("Text proposed by the Commission. Amendment. Member States shall ensure that operators of essential digital "
         "infrastructure may rely on certification schemes developed by recognised industry bodies as sufficient proof of "
         "compliance with the security requirements laid down in this Article and shall not impose additional national audits "
         "on such operators during the transition period. Justification. Proportionality.")
BOILER = ("This Regulation shall be binding in its entirety and directly applicable in all Member States. "
          "This Regulation shall enter into force on the twentieth day following that of its publication in the Official Journal "
          "of the European Union. Having regard to the Treaty on the Functioning of the European Union.")


def _texts(session):
    org = upsert_entity(session, "company", "Digital Infra Alliance", "BE", ids={"eu_tr": "123-45"})
    mep = upsert_entity(session, "person", "Anna Example", "GR", ids={"ep_mep": "990001"})
    other = upsert_entity(session, "company", "Boiler Org", "BE", ids={"eu_tr": "999-99"})
    docs = [TextDoc(source_key="l1", kind="lobby", date=date(2024, 1, 10), org_id=org.id, text=LOBBY),
            TextDoc(source_key="a1", kind="amendment", date=date(2024, 3, 1), author_ids=[mep.id], text=AMEND, title="Amendment 12"),
            TextDoc(source_key="a0", kind="amendment", date=date(2023, 12, 1), author_ids=[mep.id], text=AMEND, title="Amendment 3"),
            TextDoc(source_key="l2", kind="lobby", date=date(2024, 1, 1), org_id=other.id, text=BOILER + " We support the proposal."),
            TextDoc(source_key="a2", kind="amendment", date=date(2024, 3, 1), author_ids=[mep.id], text=BOILER + " Amendment on scope.")]
    session.add_all(docs)
    session.add(LobbyMeeting(person_id=mep.id, org_id=org.id, date=date(2024, 2, 15), topic="cybersecurity act"))
    session.flush()
    return org, mep, docs


def test_align_and_boilerplate():
    bp = lp.Boilerplate()
    al = lp.align(lp.words(AMEND), lp.words(LOBBY), bp)
    assert lp.is_match(al) and al["longest"] >= 25
    b = lp.align(lp.words(BOILER + " Amendment on scope."), lp.words(BOILER + " We support the proposal."), bp)
    assert not lp.is_match(b)
    assert "[[member states shall ensure" in lp.highlight(lp.words(AMEND), al["runs"])


def test_l01_l02(session):
    from core.pipeline import load_detectors
    from core.resolve import resolve
    org, mep, docs = _texts(session)
    resolve(session)
    load_detectors()
    run_detectors(session, ids=["L01", "L02"], ctx={})
    l01 = session.query(Flag).filter_by(detector_id="L01").all()
    assert [f.refs["amendment"] for f in l01] == [docs[1].id]  # not the earlier amendment, not the boilerplate pair
    assert l01[0].metrics["longest_run_words"] >= 25
    l02 = session.query(Flag).filter_by(detector_id="L02").one()
    assert l02.metrics["closest_days"] == 15


def test_haveyoursay_skips_citizens(session):
    from ingest import haveyoursay
    page = {"content": [
        {"id": 1, "feedback": "Please keep cash.", "userType": "EU_CITIZEN", "firstName": "Jo", "surname": "Bloggs", "organization": "",
         "country": "GRC", "dateFeedback": "2024/01/02 10:00:00", "language": "EN", "attachments": []},
        {"id": 2, "feedback": LOBBY, "userType": "BUSINESS_ASSOCIATION", "organization": "Digital Infra Alliance", "tr_number": "123-45",
         "country": "BEL", "dateFeedback": "2024/01/10 10:00:00", "language": "EN", "attachments": []}], "last": True}
    t = httpx.MockTransport(lambda req: httpx.Response(200, json=page))
    r = haveyoursay.load_publication(session, 14488, ref="COM(2024)1", transport=t)
    assert r == {"submissions": 1, "individuals_skipped": 1}
    d = session.query(TextDoc).one()
    assert d.kind == "lobby" and "Bloggs" not in json.dumps([x.text for x in session.query(TextDoc)])
    assert session.get(Entity, d.org_id).country == "BE"


def test_ep_amendment_split():
    from ingest.ep_amendments import split_amendments
    txt = "A10-0001/2025\nTabled by Anna Example\n\nAmendment 1\nText one here.\n\nAmendment 2\nTabled by Petros Other\nText two."
    a = split_amendments(txt)
    assert [(x["number"], x["tabled_by"]) for x in a] == [(1, "Anna Example"), (2, "Petros Other")]


def _social_world(session):
    pol = upsert_entity(session, "person", "Nikos Social", "GR", ids={"wikidata": "Q99000100"})
    body = upsert_entity(session, "public_body", "Dimos Theta", "GR", ids={"registry": "GRPB777"})
    firm = upsert_entity(session, "company", "Theta Asphalt Works AE", "GR", ids={"vat": "EL888000777"})
    payer = upsert_entity(session, "company", "Blue Media Ltd", "CY", ids={"vat": "CY10999999"})
    session.add(Position(person_id=pol.id, body_id=body.id, role="mayor", start=date(2019, 9, 1)))
    session.add(Relation(src_id=pol.id, dst_id=firm.id, type="owner_of"))
    t = Tender(source_key="tx", buyer_id=body.id, cpv="45233000", procedure="open", country="GR", publish_date=date(2024, 1, 1))
    session.add(t)
    session.flush()
    session.add(Contract(source_key="cx", tender_id=t.id, buyer_id=body.id, supplier_id=payer.id, value_eur=500000,
                         award_date=date(2024, 6, 1), sign_date=date(2024, 6, 5), country="GR"))
    acct = SocialAccount(person_id=pol.id, platform="bluesky", handle="nikos.example", status="confirmed",
                         followers=[[f"2024-01-{d:02d}", 1000 + 10 * d] for d in range(1, 10)] + [["2024-01-10", 9000]])
    session.add(acct)
    session.flush()
    session.add(SocialPost(account_id=acct.id, post_id="p1", at=datetime(2024, 5, 1), text="Great work by Theta Asphalt Works AE today!"))
    session.add(AdRecord(source_key="meta:1", platform="meta", page_name="Nikos Social", person_id=pol.id, payer_name="Blue Media Ltd",
                         payer_id=payer.id, start=date(2023, 5, 1), spend_min=1000, spend_max=1499))
    session.flush()
    return pol, acct


def test_sm01_sm03_sm12(session):
    from core.pipeline import load_detectors
    from core.resolve import resolve
    _social_world(session)
    resolve(session)
    load_detectors()
    run_detectors(session, ids=["SM01", "SM03", "SM12"], ctx={})
    by = {d: session.query(Flag).filter_by(detector_id=d).all() for d in ("SM01", "SM03", "SM12")}
    assert by["SM01"] and by["SM01"][0].strength == 0.8
    assert by["SM03"] and by["SM03"][0].metrics["contracts"] == 1
    assert by["SM12"] and by["SM12"][0].metrics["gain"] == 7910


def test_bluesky_fetch(session):
    from ingest import social
    pol = upsert_entity(session, "person", "Bsky Person", "GR", ids={"wikidata": "Q99000101"})
    acct = SocialAccount(person_id=pol.id, platform="bluesky", handle="bsky.example", status="confirmed")
    session.add(acct)
    session.flush()

    def h(req):
        if "getProfile" in req.url.path:
            return httpx.Response(200, json={"did": "did:plc:me", "followersCount": 321})
        return httpx.Response(200, json={"feed": [
            {"post": {"uri": "at://did:plc:me/app.bsky.feed.post/abc", "author": {"did": "did:plc:me"},
                      "record": {"text": "Hello https://example.org/x", "createdAt": "2024-05-01T10:00:00Z"}, "likeCount": 5}},
            {"post": {"uri": "at://did:plc:other/app.bsky.feed.post/zzz", "author": {"did": "did:plc:other"}, "record": {"text": "repost"}}}]})
    assert social.fetch_bluesky(session, acct, transport=httpx.MockTransport(h)) == 1
    p = session.query(SocialPost).one()
    assert p.links == ["https://example.org/x"] and p.engagement[0][1]["likes"] == 5 and acct.followers[-1][1] == 321


def test_social_keys_optional(session):
    from ingest import social
    assert social.fetch_meta_ads(session) == 0


def test_quoting_the_proposal_is_not_copying(session):
    from core.pipeline import load_detectors
    from core.resolve import resolve
    org, mep, docs = _texts(session)
    session.add(TextDoc(source_key="orig", kind="original", date=date(2023, 1, 1), text=LOBBY.split(" We also")[0]))
    session.flush()
    resolve(session)
    load_detectors()
    run_detectors(session, ids=["L01"], ctx={})
    assert session.query(Flag).filter_by(detector_id="L01").count() == 0
