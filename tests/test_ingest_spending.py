"""Diavgeia + TED mapping into tender / contract / payment (offline fixtures shaped like the live APIs)."""
import httpx

from core.models import Contract, Entity, Payment, PublicDecision, Tender
from ingest import diavgeia, ted

ORG = {"uid": "6247", "label": "ΔΗΜΟΣ ΠΕΡΙΣΤΕΡΙΟΥ", "vatNumber": "090094082", "category": "MUNICIPALITY"}
T = httpx.MockTransport(lambda req: httpx.Response(200, json=ORG))
DAY = 1796162400000  # 2026-12-01 Athens


def dec(ada, t, ex, issue=DAY):
    return {"ada": ada, "decisionTypeId": t, "subject": f"subject {ada}", "issueDate": issue, "publishTimestamp": issue + 3600_000,
            "organizationId": "6247", "signerIds": ["1"], "versionId": "v1", "status": "PUBLISHED", "extraFieldValues": ex}


def test_diavgeia_chain_tender_award_approval_payment(session):
    with diavgeia.client(T) as c:
        diavgeia.handle(session, c, dec("TEN1", "Δ.2.1", {"cpv": ["45233000-9"], "contestProgressType": "Ανοιχτή διαδικασία",
                                                          "estimatedAmount": {"amount": 500000.0}}, DAY - 90 * 86400_000))
        diavgeia.handle(session, c, dec("AW1", "Δ.2.2", {"person": [{"afm": "800821989", "name": "KERGON ΤΕΧΝΙΚΗ ΑΕ"}],
                                                         "awardAmount": {"amount": 480000.0}, "relatedDecisions": [{"ada": "TEN1"}]}, DAY - 30 * 86400_000))
        diavgeia.handle(session, c, dec("APP1", "Β.2.1", {"sponsor": [{"sponsorAFMName": {"afm": "800821989", "name": "KERGON ΤΕΧΝΙΚΗ ΑΕ"},
                                                                         "expenseAmount": {"amount": 100000.0}}]}, DAY - 5 * 86400_000))
        diavgeia.handle(session, c, dec("PAY1", "Β.2.2", {"sponsor": [{"sponsorAFMName": {"afm": "800821989", "name": "KERGON ΤΕΧΝΙΚΗ ΑΕ"},
                                                                         "expenseAmount": {"amount": 100000.0}}],
                                                         "relatedEkgrisiDapanis": "APP1", "relatedDecisions": [{"ada": "AW1"}]}, DAY - 10 * 86400_000))
        diavgeia.handle(session, c, dec("DIR1", "Δ.1", {"person": [{"afm": "132720965", "name": "Γαλαίο Ματθαίο"}],
                                                        "awardAmount": {"amount": 19999.92}, "cpv": ["39224300-1"]}))
    tn = session.query(Tender).filter_by(source_key="diavgeia:TEN1").one()
    assert tn.procedure == "open" and tn.est_value == 500000.0 and tn.buyer_id
    aw = session.query(Contract).filter_by(source_key="diavgeia:AW1").one()
    assert aw.tender_id == tn.id and aw.value_eur == 480000.0
    p = session.query(Payment).one()
    assert p.contract_id == aw.id and p.decision_date == diavgeia._date(DAY - 5 * 86400_000) and p.date < p.decision_date  # paid before approval
    d = session.query(Contract).filter_by(source_key="diavgeia:DIR1").one()
    sup = session.get(Entity, d.supplier_id)
    assert session.get(Tender, d.tender_id).procedure == "direct" and sup.attrs.get("sole_trader") is True
    assert session.query(PublicDecision).count() == 5


def test_ted_cn_and_can(session):
    cn = {"publication-number": "100-2026", "notice-type": "cn-standard", "publication-date": "2026-11-02+01:00",
          "procedure-identifier": "P-1", "procedure-type": "open", "procedure-accelerated": "false",
          "buyer-name": {"ell": ["Δήμος Αλμυρού"]}, "buyer-country": ["GRC"], "classification-cpv": ["34928400"],
          "estimated-value-lot": ["769514.4"], "deadline-receipt-tender-date-lot": ["2026-11-06+02:00"],
          "notice-title": {"ell": "Ελλάδα – Αστικός εξοπλισμός – ΑΝΑΔΕΙΞΗ ΔΙΑΔΡΟΜΩΝ"}}
    can = {"publication-number": "200-2026", "notice-type": "can-standard", "publication-date": "2026-12-02+01:00",
           "procedure-identifier": "P-1", "procedure-type": "open", "buyer-name": {"ell": ["Δήμος Αλμυρού"]}, "buyer-country": ["GRC"],
           "classification-cpv": ["34928400"], "tender-value": ["762433.99"], "result-value-notice": "762433.99",
           "received-submissions-type-code": ["t-esubm", "tenders"], "received-submissions-type-val": ["1", "1"],
           "winner-name": {"ell": ["KERGON"]}, "winner-identifier": ["800821989"], "winner-country": ["GRC"],
           "winner-decision-date": ["2026-11-20+02:00"], "contract-conclusion-date": ["2026-11-28+02:00"]}
    ted.handle(session, cn)
    ted.handle(session, can)
    tn = session.query(Tender).filter_by(source_key="ted:P-1").one()
    assert (tn.deadline_date - tn.publish_date).days == 4 and tn.n_bidders == 1 and tn.est_value == 769514.4
    ct = session.query(Contract).filter_by(source_key="ted:200-2026:0").one()
    assert ct.tender_id == tn.id and ct.value_eur == 762433.99 and ct.sign_date.isoformat() == "2026-11-28"
    sup = session.get(Entity, ct.supplier_id)
    assert sup.canonical_name == "KERGON" and sup.country == "GR"
