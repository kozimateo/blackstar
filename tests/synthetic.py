"""Synthetic dataset with planted fraud patterns (BUILD_STEPS 0.3.8). Deterministic (seeded).
`build(session)` loads it and returns TRUTH: which ids carry which planted pattern, so every detector can be
unit-tested against it."""
import random
from datetime import date, timedelta

from core.models import (Amendment, Bid, Bill, Contract, Declaration, Donation, LobbyMeeting, Payment, Position, ProjectSite,
                         PublicEvent, Relation, Tender, Trade, Vote)
from core.resolve import upsert_entity

THRESHOLD = 30000.0  # Greek direct-award limit for works/services used by the planted T03 split
CPVS = ["45233000", "72000000", "33600000", "90910000", "79340000", "30200000", "45210000", "71300000"]


def _d(y, m, d):
    return date(y, m, d)


def build(session, seed=7):
    rnd = random.Random(seed)
    T = {"split": [], "single_bid_buyer": None, "short_deadline": [], "price_outlier": [], "inflated": [],
         "paid_before_sign": [], "lockin": None, "cartel": [], "cartel_tenders": [], "near_estimate": [],
         "brand_new": [], "fake_competitors": [], "mass_address": [], "tiny_huge": [], "politician_link": None,
         "ownership_cycle": [], "er_merge": [], "er_review": [], "er_no_merge": [], "er_person_merge": []}
    buyers = [upsert_entity(session, "public_body", f"Dimos {n}", "GR", ids={"registry": f"GRPB{i:03d}"},
                            attrs={"region": r, "city": n})
              for i, (n, r) in enumerate([("Alfa", "Attica"), ("Vita", "Attica"), ("Gamma", "Crete"),
                                          ("Delta", "Macedonia"), ("Epsilon", "Thessaly"), ("Zeta", "Epirus")])]
    ministry = upsert_entity(session, "public_body", "Ypourgeio Ypodomon", "GR", ids={"registry": "GRPB900"})
    companies, directors = [], []
    for i in range(60):
        c = upsert_entity(session, "company", f"Company {i:02d} Techniki AE", "GR", ids={"vat": f"EL{800000000 + i}"},
                          attrs={"address": f"Odos {i} 10, {10431 + i} Athina", "city": "athina",
                                 "incorporation_date": str(_d(2005 + i % 13, 1 + i % 12, 1 + i % 27)),
                                 "employees": 10 + i, "revenue": 500_000 + 40_000 * i,
                                 "phone": f"+30210{5550000 + i}", "website": f"https://company{i:02d}.gr"})
        p = upsert_entity(session, "person", f"Director {i:02d} Person", "GR", ids={"registry": f"GRP{i:05d}"})
        session.add(Relation(src_id=p.id, dst_id=c.id, type="officer_of", start=_d(2015, 1, 1)))
        companies.append(c)
        directors.append(p)

    def tender(buyer, cpv, est, pub, n_bid, proc="open", days=40, key=None, urgency=False):
        t = Tender(source_key=key or f"T{rnd.random():.12f}", buyer_id=buyer.id, cpv=cpv, procedure=proc,
                   urgency=urgency, est_value=est, currency="EUR", value_eur=est, publish_date=pub,
                   deadline_date=pub + timedelta(days=days), n_bidders=n_bid, country="GR", title=f"Works {cpv}")
        session.add(t)
        session.flush()
        return t

    def award(t, supplier, value, sign, final=None, bids=None, pay_offset=45):
        c = Contract(source_key=f"C{t.id}", tender_id=t.id, buyer_id=t.buyer_id, supplier_id=supplier.id, cpv=t.cpv,
                     value_initial=value, value_final=final or value, currency="EUR", value_eur=final or value,
                     award_date=sign - timedelta(days=5), decision_date=sign - timedelta(days=5), sign_date=sign,
                     country="GR")
        session.add(c)
        session.flush()
        for rank, (bidder, amount) in enumerate(bids or [(supplier, value)], start=1):
            session.add(Bid(tender_id=t.id, bidder_id=bidder.id, amount=amount, rank=rank, won=bidder.id == supplier.id))
        session.add(Payment(contract_id=c.id, payer_id=t.buyer_id, payee_id=supplier.id, amount=value * 0.5,
                            currency="EUR", value_eur=value * 0.5, date=sign + timedelta(days=pay_offset),
                            decision_date=sign + timedelta(days=pay_offset - 3)))
        return c

    # ---- normal background ----
    for k in range(400):
        b = buyers[k % 5]
        cpv = CPVS[k % len(CPVS)]
        est = round(rnd.lognormvariate(11.5, 0.8), 2)
        pub = _d(2021, 1, 1) + timedelta(days=rnd.randrange(0, 1300))
        n = rnd.randint(2, 6)
        t = tender(b, cpv, est, pub, n)
        bidders = rnd.sample(companies[:40], n)
        amounts = sorted(round(est * rnd.uniform(0.78, 0.97), 2) for _ in bidders)
        award(t, bidders[0], amounts[0], pub + timedelta(days=60 + rnd.randrange(0, 20)),
              bids=list(zip(bidders, amounts)))

    # ---- T01: buyer Zeta runs 20 single-bid competitive tenders ----
    T["single_bid_buyer"] = buyers[5].id
    for k in range(20):
        t = tender(buyers[5], CPVS[k % 4], 80000 + 1000 * k, _d(2023, 1, 5) + timedelta(days=14 * k), 1)
        award(t, companies[40 + k % 5], 79000 + 1000 * k, t.publish_date + timedelta(days=60))
    # ---- T03: splitting just under THRESHOLD (same buyer + supplier + CPV within 60 days) ----
    sup = companies[45]
    for k, frac in enumerate((0.96, 0.98, 0.95, 0.99)):
        t = tender(buyers[1], "45233000", THRESHOLD * frac, _d(2024, 3, 1) + timedelta(days=15 * k), 1, proc="direct",
                   days=10)
        T["split"].append(award(t, sup, round(THRESHOLD * frac, 2), t.publish_date + timedelta(days=12)).id)
    # ---- T04: very short tender periods ----
    for k in range(5):
        t = tender(buyers[2], "30200000", 150000, _d(2023, 6, 1) + timedelta(days=20 * k), 2, days=4)
        award(t, companies[k], 140000, t.publish_date + timedelta(days=30), bids=[(companies[k], 140000),
                                                                                (companies[k + 1], 145000)])
        T["short_deadline"].append(t.id)
    # ---- T05: price outlier ----
    t = tender(buyers[3], "79340000", 3_000_000, _d(2024, 2, 1), 2)
    T["price_outlier"].append(award(t, companies[7], 2_950_000, _d(2024, 4, 1), bids=[(companies[7], 2_950_000),
                                                                                    (companies[8], 2_990_000)]).id)
    # ---- T06: inflated after award ----
    t = tender(buyers[0], "45210000", 400000, _d(2023, 2, 1), 3)
    c = award(t, companies[9], 390000, _d(2023, 4, 1), final=640000)
    for k in range(3):
        session.add(Amendment(contract_id=c.id, date=_d(2023, 6 + k, 1), value_delta=83333, reason_text="extra works"))
    T["inflated"].append(c.id)
    # ---- T08: paid before signature ----
    t = tender(buyers[4], "71300000", 120000, _d(2024, 1, 10), 2)
    c = award(t, companies[11], 115000, _d(2024, 3, 1), pay_offset=-20)
    T["paid_before_sign"].append(c.id)
    # ---- T09: lock-in: buyer Gamma gives most IT (72000000) spend to one supplier ----
    T["lockin"] = (buyers[2].id, companies[12].id)
    for k in range(12):
        t = tender(buyers[2], "72000000", 200000, _d(2022, 1, 15) + timedelta(days=90 * k), 2)
        award(t, companies[12], 195000, t.publish_date + timedelta(days=50),
              bids=[(companies[12], 195000), (companies[13], 199000)])
    # ---- T10: cartel of 3 rotating winners at buyer Delta, losing bids within 1% ----
    cartel = companies[20:23]
    T["cartel"] = [c.id for c in cartel]
    for k in range(12):
        t = tender(buyers[3], "90910000", 300000, _d(2022, 3, 1) + timedelta(days=60 * k), 3)
        win = cartel[k % 3]
        others = [c for c in cartel if c is not win]
        base = 280000
        bl = [(win, base), (others[0], base * 1.031), (others[1], base * 1.034)]
        if k % 2:
            bl.append((companies[24 + k % 4], base * 1.12))
        award(t, win, base, t.publish_date + timedelta(days=50), bids=bl)
        T["cartel_tenders"].append(t.id)
    # ---- T11: wins at 99% of the secret estimate, repeatedly ----
    for k in range(6):
        t = tender(buyers[4], "33600000", 500000, _d(2022, 5, 1) + timedelta(days=100 * k), 2)
        T["near_estimate"].append(award(t, companies[14], 496000, t.publish_date + timedelta(days=45),
                                        bids=[(companies[14], 496000), (companies[15], 510000)]).id)
    # ---- C01: brand-new company wins big ----
    newco = upsert_entity(session, "company", "Neo Erga IKE", "GR", ids={"vat": "EL899000001"},
                          attrs={"incorporation_date": "2024-05-01", "employees": 2, "revenue": 0,
                                 "address": "Leof. Kifisias 1, 11523 Athina", "city": "athina"})
    t = tender(buyers[0], "45233000", 1_900_000, _d(2024, 5, 20), 2)
    T["brand_new"].append(award(t, newco, 1_850_000, _d(2024, 6, 10),
                                bids=[(newco, 1_850_000), (companies[30], 1_880_000)]).id)
    T["tiny_huge"].append(newco.id)
    # ---- C03: fake competitors (share a director, address and phone) ----
    f1 = upsert_entity(session, "company", "Kataskevastiki Voreiou OE", "GR", ids={"vat": "EL899000002"},
                       attrs={"address": "Egnatia 100, 54630 Thessaloniki", "phone": "+302310999000", "city": "thessaloniki",
                              "incorporation_date": "2019-02-01"})
    f2 = upsert_entity(session, "company", "Erga Makedonias EE", "GR", ids={"vat": "EL899000003"},
                       attrs={"address": "Egnatia 100, 54630 Thessaloniki", "phone": "+302310999000", "city": "thessaloniki",
                              "incorporation_date": "2020-07-01"})
    boss = upsert_entity(session, "person", "Kostas Front", "GR", ids={"registry": "GRP90001"})
    for f in (f1, f2):
        session.add(Relation(src_id=boss.id, dst_id=f.id, type="officer_of", start=_d(2019, 2, 1)))
    t = tender(buyers[3], "45233000", 700000, _d(2024, 2, 1), 2)
    award(t, f1, 690000, _d(2024, 3, 20), bids=[(f1, 690000), (f2, 699000)])
    T["fake_competitors"] = [t.id, f1.id, f2.id]
    # ---- C04: mass-registration address ----
    for k in range(25):
        e = upsert_entity(session, "company", f"Virtual Office Client {k}", "CY", ids={"vat": f"CY1000{k:04d}"},
                          attrs={"address": "Arch. Makariou III 155, 3026 Limassol", "city": "limassol"})
        T["mass_address"].append(e.id)
    # ---- P01: mayor of Alfa; declared relative is officer of a company that wins from Alfa ----
    mayor = upsert_entity(session, "person", "Nikos Dimarchos", "GR", ids={"wikidata": "Q99000001"},
                          attrs={"dob": "1970-03-03"})
    session.add(Position(person_id=mayor.id, body_id=buyers[0].id, role="mayor", start=_d(2019, 9, 1)))
    rel = upsert_entity(session, "person", "Maria Dimarchou", "GR", ids={"registry": "GRP90002"})
    session.add(Relation(src_id=rel.id, dst_id=mayor.id, type="declared_relative_of", start=_d(2019, 1, 1)))
    linked = upsert_entity(session, "company", "Oikogeneiaki Kataskevi AE", "GR", ids={"vat": "EL899000004"},
                           attrs={"incorporation_date": "2018-01-01", "address": "Ermou 5, 10563 Athina"})
    session.add(Relation(src_id=rel.id, dst_id=linked.id, type="officer_of", start=_d(2018, 1, 1)))
    t = tender(buyers[0], "45233000", 450000, _d(2023, 9, 1), 2)
    pc = award(t, linked, 440000, _d(2023, 10, 20), bids=[(linked, 440000), (companies[31], 447000)])
    session.add(Declaration(person_id=mayor.id, year=2023, assets=400000, income=60000,
                            interests={"relatives": ["Maria Dimarchou"]}, filed_date=_d(2024, 6, 30)))
    T["politician_link"] = {"person": mayor.id, "relative": rel.id, "company": linked.id, "contract": pc.id,
                            "buyer": buyers[0].id}
    # ---- N03: circular ownership ----
    o = [upsert_entity(session, "company", f"Holding {x} Ltd", "CY", ids={"registry": f"HE{x}"}) for x in "ABC"]
    for a, b in ((0, 1), (1, 2), (2, 0)):
        session.add(Relation(src_id=o[a].id, dst_id=o[b].id, type="owner_of"))
    T["ownership_cycle"] = [x.id for x in o]
    # ---- G: a funded project site ----
    site = ProjectSite(source_key="KOH-1", programme="Kohesio", name="Rural road upgrade", lat=39.3, lon=21.2,
                       funded_amount=1_200_000, claimed_status="completed", claimed_completion_date=_d(2023, 12, 1),
                       region="Thessaly", country="GR")
    session.add(site)
    # ---- entity-resolution scenarios ----
    a = upsert_entity(session, "company", "ΔΟΜΙΚΗ ΑΤΤΙΚΗΣ Α.Ε.", "GR", ids={"vat": "EL099111222"},
                      attrs={"address": "Panepistimiou 10, 10671 Athina"})
    b = upsert_entity(session, "company", "Domiki Attikis S.A.", "GR", attrs={"address": "Panepistimiou 10, 10671 Athens"})
    from core.models import Identifier
    session.add(Identifier(entity_id=b.id, scheme="vat", value="EL099111222"))
    T["er_merge"].append((a.id, b.id))
    c1 = upsert_entity(session, "company", "Alpha Build Ltd", "GR", attrs={"address": "Stadiou 3, 10562 Athina",
                                                                            "phone": "+302103330000"})
    c2 = upsert_entity(session, "company", "ALPHA BUILD", "GR", attrs={"address": "Stadiou 3, 10562 Athina",
                                                                        "phone": "+30 210 333 0000"})
    T["er_merge"].append((c1.id, c2.id))
    d1 = upsert_entity(session, "company", "Beta Technical", "GR", attrs={"address": "Akadimias 20, 10671 Athina"})
    d2 = upsert_entity(session, "company", "BETA TECHNICAL", "GR", attrs={"address": "Solonos 1, 10671 Athina"})
    T["er_review"].append((d1.id, d2.id))
    p1 = upsert_entity(session, "person", "Georgios Papadopoulos", "GR", attrs={"dob": "1961-01-01"})
    p2 = upsert_entity(session, "person", "Georgios Papadopoulos", "GR", attrs={"dob": "1979-05-05"})
    p3 = upsert_entity(session, "person", "Georgios Papadopoulos", "GR")
    T["er_no_merge"] += [(p1.id, p2.id), (p1.id, p3.id)]
    q1 = upsert_entity(session, "person", "Eleni Vouleftou", "GR", attrs={"dob": "1975-02-02"})
    q2 = upsert_entity(session, "person", "ΕΛΕΝΗ ΒΟΥΛΕΥΤΟΥ", "GR", attrs={"dob": "1975-02-02"})
    for q in (q1, q2):
        session.add(Position(person_id=q.id, body_id=ministry.id, role="deputy minister", start=_d(2023, 7, 1)))
    T["er_person_merge"].append((q1.id, q2.id))

    # ---- C02: website registered after the tender was published ----
    late_web = upsert_entity(session, "company", "Digital Erga AE", "GR", ids={"vat": "EL899000010"},
                             attrs={"incorporation_date": "2015-01-01", "website": "https://digital-erga.gr",
                                    "website_registered": "2024-04-10"})
    t = tender(buyers[2], "72000000", 300000, _d(2024, 4, 1), 2)
    T["c02"] = award(t, late_web, 290000, _d(2024, 5, 20), bids=[(late_web, 290000), (companies[33], 295000)]).id
    # ---- C05: owned through a BVI company ----
    bvi = upsert_entity(session, "company", "Blue Lagoon Holdings Ltd", "VG", ids={"registry": "VG:1999888"})
    hid = upsert_entity(session, "company", "Aigaio Ypodomes AE", "GR", ids={"vat": "EL899000011"},
                        attrs={"incorporation_date": "2012-01-01"})
    session.add(Relation(src_id=bvi.id, dst_id=hid.id, type="owner_of"))
    t = tender(buyers[1], "45233000", 900000, _d(2023, 11, 1), 2)
    T["c05"] = (award(t, hid, 880000, _d(2024, 1, 10), bids=[(hid, 880000), (companies[34], 895000)]).id, hid.id)
    # ---- C06: a director matches a sanctions entry by registry identifier ----
    from core.models import SanctionEntry, SanctionMatch
    sanc_dir = upsert_entity(session, "person", "Viktor Sanktionov", "CY", ids={"registry": "PASSCY77"},
                             attrs={"dob": "1966-06-06"})
    sco = upsert_entity(session, "company", "Eastern Supply Ltd", "CY", ids={"vat": "CY10999999"},
                        attrs={"incorporation_date": "2010-01-01"})
    session.add(Relation(src_id=sanc_dir.id, dst_id=sco.id, type="officer_of"))
    session.add(SanctionEntry(id="NK-test-1", schema="Person", name="Viktor Sanktionov", name_latin="viktor sanktionov",
                              countries=["CY"], birth_date="1966-06-06", identifiers=["PASSCY77"], topics=["sanction"]))
    session.flush()
    session.add(SanctionMatch(entity_id=sanc_dir.id, entry_id="NK-test-1", score=0.9, basis=["name", "identifier"],
                              topics=["sanction"]))
    t = tender(buyers[4], "30200000", 400000, _d(2024, 2, 1), 2)
    T["c06"] = (award(t, sco, 390000, _d(2024, 3, 15), bids=[(sco, 390000), (companies[35], 398000)]).id, sco.id)
    # ---- C08: dormant revival ----
    dorm = upsert_entity(session, "company", "Palaia Etaireia OE", "GR", ids={"vat": "EL899000012"},
                         attrs={"incorporation_date": "2001-01-01", "last_filing_date": "2019-03-01"})
    t = tender(buyers[3], "45233000", 600000, _d(2024, 6, 1), 2)
    T["c08"] = award(t, dorm, 590000, _d(2024, 7, 20), bids=[(dorm, 590000), (companies[36], 598000)]).id
    # ---- C09: phoenix ----
    old = upsert_entity(session, "company", "Chreokopimeni AE", "GR", ids={"vat": "EL899000013"},
                        attrs={"incorporation_date": "2010-01-01", "dissolution_date": "2022-03-01", "status": "liquidation",
                               "insolvency_history": True})
    newp = upsert_entity(session, "company", "Nea Arxi AE", "GR", ids={"vat": "EL899000014"},
                         attrs={"incorporation_date": "2022-06-15"})
    phx = upsert_entity(session, "person", "Petros Phoenix", "GR", ids={"registry": "GRP90010"})
    session.add_all([Relation(src_id=phx.id, dst_id=old.id, type="officer_of"),
                     Relation(src_id=phx.id, dst_id=newp.id, type="officer_of")])
    t = tender(buyers[0], "45233000", 500000, _d(2024, 1, 15), 2)
    T["c09"] = (award(t, newp, 490000, _d(2024, 3, 1), bids=[(newp, 490000), (companies[37], 497000)]).id, newp.id, old.id)
    # ---- C10: restaurant (KAD 56.10) wins a road-works contract ----
    rest = upsert_entity(session, "company", "Taverna Kalimera OE", "GR", ids={"vat": "EL899000015"},
                         attrs={"incorporation_date": "2008-01-01", "activity_codes": ["KAD:56.10.10"]})
    okc = companies[38]
    okc.attrs = {**(okc.attrs or {}), "activity_codes": ["KAD:41.20.20"]}
    t = tender(buyers[1], "45233000", 200000, _d(2024, 2, 10), 2)
    T["c10"] = award(t, rest, 195000, _d(2024, 4, 1), bids=[(rest, 195000), (okc, 199000)]).id
    t = tender(buyers[1], "45233000", 210000, _d(2024, 2, 20), 1)
    T["c10_ok"] = award(t, okc, 205000, _d(2024, 4, 5)).id
    # ---- C11: one director on 12 company boards, 3 set up the same day ----
    carousel = upsert_entity(session, "person", "Ioannis Polythesis", "GR", ids={"registry": "GRP90011"})
    shells = [upsert_entity(session, "company", f"Shell {k} IKE", "GR", ids={"vat": f"EL89910{k:04d}"},
                            attrs={"incorporation_date": "2023-05-05" if k < 3 else f"201{k % 10}-01-01"}) for k in range(12)]
    for sh in shells:
        session.add(Relation(src_id=carousel.id, dst_id=sh.id, type="officer_of"))
    t = tender(buyers[2], "79340000", 150000, _d(2024, 3, 1), 2)
    T["c11"] = (award(t, shells[0], 145000, _d(2024, 4, 15), bids=[(shells[0], 145000), (companies[39], 149000)]).id,
                shells[0].id, carousel.id)

    # ================= Phase 3 plants =================
    from core.models import Position as _Pos
    # T02: buyer awards almost everything directly
    eta = upsert_entity(session, "public_body", "Dimos Eta", "GR", ids={"registry": "GRPB007"})
    T["t02_buyer"] = eta.id
    for k in range(8):
        t = tender(eta, CPVS[k % 4], 120000, _d(2023, 3, 1) + timedelta(days=30 * k), 1, proc="direct", days=5)
        award(t, companies[k + 1], 118000, t.publish_date + timedelta(days=10))
    t = tender(eta, "45233000", 90000, _d(2024, 1, 1), 3)
    award(t, companies[2], 85000, _d(2024, 3, 1), bids=[(companies[2], 85000), (companies[3], 87000), (companies[4], 88000)])
    # T07: awarded 10 days before the 25 June 2023 election
    t = tender(buyers[0], "45233000", 400000, _d(2023, 4, 1), 3)
    T["t07"] = award(t, companies[16], 390000, _d(2023, 6, 20),
                     bids=[(companies[16], 390000), (companies[17], 395000), (companies[18], 399000)]).id
    # T12: brand named without 'or equivalent'
    t = tender(buyers[2], "30200000", 250000, _d(2024, 5, 1), 2)
    t.title = "Supply of Cisco Catalyst switches and Microsoft licences"
    T["t12"] = t.id
    award(t, companies[19], 240000, _d(2024, 6, 15), bids=[(companies[19], 240000), (companies[20], 249000)])
    # T13: big contract with no winner named
    from core.models import Contract as _C
    c13 = _C(source_key="T13-missing", buyer_id=buyers[1].id, supplier_id=None, cpv="45233000", value_initial=300000,
             value_final=300000, value_eur=300000, award_date=_d(2024, 2, 2), country="GR")
    session.add(c13)
    session.flush()
    T["t13"] = c13.id
    # T14: buyer that normally pays 30-60 days after approval; one payment the same day
    theta_pay = upsert_entity(session, "public_body", "Dimos Iota", "GR", ids={"registry": "GRPB009"})
    for k in range(14):
        session.add(Payment(payer_id=theta_pay.id, payee_id=companies[25].id, amount=10000, value_eur=10000,
                            decision_date=_d(2023, 1, 10) + timedelta(days=20 * k), date=_d(2023, 1, 10) + timedelta(days=20 * k + 30 + k % 5 * 6)))
    fast = Payment(payer_id=theta_pay.id, payee_id=companies[26].id, amount=95000, value_eur=95000,
                   decision_date=_d(2024, 1, 10), date=_d(2024, 1, 10))
    session.add(fast)
    session.flush()
    T["t14"] = fast.id
    # N02: second linked fake competitor also wins from the same buyer
    t = tender(buyers[3], "45233000", 300000, _d(2024, 5, 1), 2)
    award(t, f2, 295000, _d(2024, 6, 1), bids=[(f2, 295000), (companies[27], 299000)])
    # N05: new company suddenly wins from 5 buyers in one quarter
    star = upsert_entity(session, "company", "Astro Technika AE", "GR", ids={"vat": "EL899000020"},
                         attrs={"incorporation_date": "2016-01-01"})
    T["n05"] = star.id
    for k, b in enumerate(buyers[:5]):
        t = tender(b, "72000000", 90000, _d(2024, 7, 1) + timedelta(days=5 * k), 2)
        award(t, star, 88000, t.publish_date + timedelta(days=30), bids=[(star, 88000), (companies[28], 89000)])
    # X01 + X02: buyer with 520 small purchases, digits skewed to 5-9 and many round values
    kappa = upsert_entity(session, "public_body", "Dimos Kappa", "GR", ids={"registry": "GRPB010"})
    T["x01_buyer"] = kappa.id
    rows = []
    for k in range(520):
        v = float(rnd.choice([5000, 6000, 7000, 8000, 9000])) if k % 10 < 7 else round(rnd.uniform(5000, 9999), 2)
        rows.append(_C(source_key=f"X01-{k}", buyer_id=kappa.id, supplier_id=companies[k % 40].id, cpv="30192000",
                       value_initial=v, value_final=v, value_eur=v, award_date=_d(2023, 1, 1) + timedelta(days=k % 700), country="GR"))
    session.add_all(rows)
    # X03: a month with a huge spike for buyer Epsilon
    t = tender(buyers[4], "45210000", 20_000_000, _d(2022, 8, 1), 3)
    T["x03"] = award(t, companies[29], 19_500_000, _d(2022, 8, 25),
                     bids=[(companies[29], 19_500_000), (companies[30], 19_800_000), (companies[31], 19_900_000)]).id
    # X05: single-bid rate jumps when a new mayor takes office (2024Q1)
    lam = upsert_entity(session, "public_body", "Dimos Lambda", "GR", ids={"registry": "GRPB011"})
    T["x05_buyer"] = lam.id
    for q in range(12):
        for j in range(3):
            pub = _d(2022 + q // 4, 1 + 3 * (q % 4), 5 + 7 * j)
            single = q >= 8
            t = tender(lam, CPVS[(q + j) % 8], 60000, pub, 1 if single else 3)
            w = companies[(q + j) % 10]
            award(t, w, 58000, pub + timedelta(days=20), bids=[(w, 58000)] if single else
                  [(w, 58000), (companies[11], 59000), (companies[12], 59500)])
    newmayor = upsert_entity(session, "person", "Andreas Neos", "GR", ids={"wikidata": "Q99000002"})
    session.add(_Pos(person_id=newmayor.id, body_id=lam.id, role="mayor", start=_d(2024, 1, 1)))
    session.flush()
    T["buyers"] = [x.id for x in buyers]
    T["threshold"] = THRESHOLD
    # ---- P02-P09: people-in-power plants ----
    P = T["people"] = {}
    # P02: wealth jump the income can't explain
    rich = upsert_entity(session, "person", "Kostas Ploutos", "GR", ids={"wikidata": "Q99000010"})
    session.add(Position(person_id=rich.id, body_id=ministry.id, role="Υφυπουργός Υποδομών", start=_d(2021, 1, 1)))
    session.add_all([Declaration(person_id=rich.id, year=2022, assets=200000, income=50000, filed_date=_d(2023, 6, 1)),
                     Declaration(person_id=rich.id, year=2023, assets=900000, income=55000, filed_date=_d(2024, 6, 1))])
    P["p02"] = rich.id
    # P03: trade 10 days before a hearing in the same sector
    trader = upsert_entity(session, "person", "Jane Q Trader", "US", ids={"bioguide": "T000999"})
    ev = PublicEvent(source_key="ev:1", kind="hearing", date=_d(2024, 5, 20), sector="defence", title="Armed Services: drones",
                     person_ids=[trader.id])
    session.add(ev)
    session.flush()
    tr = Trade(source_key="tr:1", person_id=trader.id, owner="spouse", date=_d(2024, 5, 10), ticker="DRNX", asset="Drone Corp",
               kind="purchase", amount_min=15001, amount_max=50000, sector="defence")
    session.add(tr)
    session.add(Trade(source_key="tr:2", person_id=trader.id, owner="self", date=_d(2024, 1, 2), ticker="AAPL", kind="sale",
                      amount_min=1001, amount_max=15000, sector="technology"))
    session.flush()
    P["p03"] = (tr.id, ev.id)
    # P04: leaves the post of director-general, joins a supplier 8 months later
    dg = upsert_entity(session, "person", "Eleni Portes", "GR", ids={"registry": "GRP91000"})
    session.add(Position(person_id=dg.id, body_id=buyers[2].id, role="Γενική Διευθύντρια", start=_d(2018, 1, 1), end=_d(2022, 12, 31)))
    session.add(Relation(src_id=dg.id, dst_id=companies[40].id, type="officer_of", start=_d(2023, 9, 1)))
    t = tender(buyers[2], "45000000", 300000, _d(2021, 3, 1), 3)
    award(t, companies[40], 290000, _d(2021, 5, 1))
    P["p04"] = (dg.id, companies[40].id)
    # P05: declared energy shares, votes on an energy bill
    mp = upsert_entity(session, "person", "Petros Vouleftis", "GR", ids={"ep_mep": "999001"})
    session.add(Declaration(person_id=mp.id, year=2024, assets=100000, income=80000, interests={"sectors": ["energy"]}))
    bill = Bill(source_key="b:1", title="Directive on renewable energy permits", sector="energy", date=_d(2024, 4, 1))
    bill2 = Bill(source_key="b:2", title="Fisheries quota", sector="agriculture", date=_d(2024, 4, 1))
    session.add_all([bill, bill2])
    session.flush()
    session.add_all([Vote(person_id=mp.id, bill_id=bill.id, date=_d(2024, 4, 1), value="FOR"),
                     Vote(person_id=mp.id, bill_id=bill2.id, date=_d(2024, 4, 1), value="FOR")])
    session.flush()
    P["p05"] = (mp.id, bill.id)
    # P06: lobby meeting with Delta, contract from Delta 40 days later
    lm = LobbyMeeting(person_id=None, org_id=companies[41].id, date=_d(2023, 2, 1), topic=f"waste contract | body:{buyers[3].id}")
    session.add(lm)
    session.flush()
    t = tender(buyers[3], "90500000", 800000, _d(2023, 2, 10), 1, proc="negotiated", days=10)
    award(t, companies[41], 790000, _d(2023, 3, 18))
    P["p06"] = lm.id
    # P07: declared relative is a sole trader paid by the mayor's own body
    mayor2 = upsert_entity(session, "person", "Giorgos Archon", "GR", ids={"wikidata": "Q99000011"})
    session.add(Position(person_id=mayor2.id, body_id=buyers[4].id, role="mayor", start=_d(2019, 9, 1)))
    sole = upsert_entity(session, "sole_trader", "Anna Archontissa", "GR", ids={"vat": "EL155000001"})
    session.add(Relation(src_id=sole.id, dst_id=mayor2.id, type="declared_relative_of", attrs={"relation": "spouse"}))
    t = tender(buyers[4], "79000000", 30000, _d(2022, 6, 1), 1, proc="negotiated")
    award(t, sole, 29500, _d(2022, 7, 1))
    P["p07"] = (mayor2.id, sole.id)
    # P08: MP holds a seat in 2023 but has no 2023 declaration (2022 filed late)
    late = upsert_entity(session, "person", "Sofia Argoporos", "GR", ids={"wikidata": "Q99000012"})
    session.add(Position(person_id=late.id, body_id=ministry.id, role="μέλος της Βουλής των Ελλήνων", start=_d(2019, 7, 1)))
    session.add(Declaration(person_id=late.id, year=2022, assets=50000, income=40000, filed_date=_d(2023, 9, 1), due_date=_d(2023, 6, 30)))
    P["p08"] = late.id
    # P09: donor company to a minister, contract from the ministry 1 year later
    minister = upsert_entity(session, "person", "Michalis Ypourgos", "GR", ids={"wikidata": "Q99000013"})
    session.add(Position(person_id=minister.id, body_id=ministry.id, role="Υπουργός Υποδομών", start=_d(2023, 7, 1)))
    session.add(Donation(source_key="d:1", donor_id=companies[42].id, recipient_id=minister.id, date=_d(2023, 5, 1), amount=20000))
    t = tender(ministry, "45230000", 2000000, _d(2024, 3, 1), 2)
    award(t, companies[42], 1950000, _d(2024, 5, 20))
    P["p09"] = (companies[42].id, minister.id)
    return T
