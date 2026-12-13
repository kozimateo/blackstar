"""Phase 7 (advanced and watchdog modules), offline: M3 Fair Price, M2 Copy-Paste, M6 Promises, W1 Mirror Gap,
W5 Elections, W7 Profit Shift, W6 Property, W2 Claim vs Plume, W8 Double Dip, M7 Risk, M8 Citizen Check."""
import io
import json
import random
from datetime import date, datetime, timedelta

import httpx
import pytest

from core.models import (AidProject, CbcrRow, CitizenTask, ClimateClaim, ConsultReport, Contract, ElectionStation, Entity, Flag, Plume,
                         PriceObs, ProjectSite, Promise, PropertyTitle, TradeFlow)
from detectors.base import run_detectors


def _load():
    from core.pipeline import load_detectors
    load_detectors()


# ---------------------------------------------------------------- M3
def test_quantity_extraction():
    from engines.fairprice import extract_quantity as q
    assert q("Dostawa 40 szt. laptopów oraz monitorów", "laptop")[0] == 40
    assert q("Προμήθεια 120 φορητών υπολογιστών για σχολεία", "laptop")[0] == 120
    assert q("Lieferung von 1.200 Notebooks", "laptop")[0] == 1200
    assert q("DE-dzp.272-559/24 Dostawa laptopa komputerowego", "laptop") is None       # reference numbers aren't quantities
    assert q("Laptop 14 inch, 16 GB RAM", "laptop") is None
    assert q("reabilitare drum pe o lungime de 12,5 km", "road")[0] == 12.5
    assert q("Ανέγερση νηπιαγωγείου εμβαδού 650 τ.μ.", "building")[0] == 650
    a = q("Neubau Grundschule 3.800 m² und Sporthalle 1.200 m²", "building")
    assert a[0] == 3800 and a[2] < 0.8


def test_parse_notice_lots_and_values():
    from engines.fairprice import parse_notice
    n = {"publication-number": "1-2025", "publication-date": "2025-03-01+01:00", "notice-title": {"eng": ["Roads"]},
         "description-lot": {"ron": ["Reabilitare drum 10 km", "Reabilitare drum 4 km"]}, "result-value-lot": ["10000000", "4000000"],
         "result-value-cur-lot": ["RON", "RON"], "buyer-country": ["ROU"], "classification-cpv": ["45233142"], "procedure-type": "open"}
    obs = parse_notice(n, "road")
    assert [o["quantity"] for o in obs] == [10, 4] and obs[0]["currency"] == "RON" and obs[0]["country"] == "RO" and obs[0]["source_key"].endswith("/lot1")


def _fill_prices(session, n=120, seed=3):
    rnd = random.Random(seed)
    for i in range(n):
        q = rnd.choice([5, 10, 20, 40, 80])
        unit = 900 * rnd.uniform(0.8, 1.25)
        session.add(PriceObs(source_key=f"t:{i}", category="laptop", cpv="30213100", quantity=q, unit="device", confidence=0.85,
                             value_eur=unit * q, unit_price=unit, unit_price_real=unit, year=2025, country="DE", buyer_name=f"Buyer {i % 9}"))
    session.add(PriceObs(source_key="t:over", category="laptop", cpv="30213100", quantity=20, unit="device", confidence=0.85, value_eur=3200 * 20,
                         unit_price=3200, unit_price_real=3200, year=2025, country="DE", buyer_name="Expensive Ministry"))
    session.flush()


def test_fairprice_model_and_flags(session):
    from engines import fairprice
    _fill_prices(session)
    r = fairprice.fit(session, "laptop")
    assert r["n"] >= 100 and r["share_above_p90"] < 0.25
    o = session.query(PriceObs).filter_by(source_key="t:over").one()
    assert o.n_comp >= 15 and o.unit_price > o.p90 and 700 < o.p50 < 1200
    _load()
    run_detectors(session, ids=["F01"])
    f = session.query(Flag).filter_by(detector_id="F01").all()
    assert any(x.metrics["unit_price"] == 3200 for x in f)
    bt = fairprice.backtest(session, "laptop")
    assert bt["planted"]["x3.0"] >= 0.9
    idx = fairprice.overpay_index(session, "laptop", "country")
    assert idx and idx[0]["key"] == "DE"


def test_real_price_normalisation(monkeypatch):
    from engines import fairprice as fp
    monkeypatch.setattr(fp, "hicp", lambda: {("EL", "2020"): 100.0, ("EL", "2025"): 120.0})
    monkeypatch.setattr(fp, "pli", lambda cat: {("EL", "2020"): 80.0})
    real, f = fp.real_price(1000, "GR", 2020, "road")
    assert real == pytest.approx(1000 * 1.2 / 0.8)


# ---------------------------------------------------------------- M2
WIKI = ("Public procurement refers to the process by which governments and state-owned enterprises purchase goods and services "
        "from the private sector. As public procurement accounts for a substantial portion of the taxpayers money, governments are "
        "expected to carry it out efficiently and with high standards of conduct in order to ensure high quality of service delivery "
        "and safeguard the public interest. ") * 3


def _orig(n=600, seed=1):
    rnd = random.Random(seed)
    words = "regional transport plan corridor freight capacity ports islands ferries demand model scenario baseline growth rate "\
            "investment priority network maintenance budget authority municipality traffic survey results counts peak hour".split()
    return " ".join(rnd.choice(words) for _ in range(n)) + "."


def test_copypaste_coverage_and_report_match(session, monkeypatch):
    from engines import copypaste as cp
    base = ConsultReport(source_key="a", text=_orig(800, 1) + " " + WIKI, title="A", buyer_name="Ministry X", value_eur=60000, pages=4)
    other = ConsultReport(source_key="b", text=_orig(800, 1) + " " + WIKI, title="B", buyer_name="Region Y", value_eur=55000, pages=4)
    session.add_all([base, other])
    session.flush()
    monkeypatch.setattr(cp, "wikipedia_sources", lambda text, **k: [{"kind": "wikipedia", "ref": "en:Public procurement", "title": "Public procurement",
                                                                     "url": "https://en.wikipedia.org/wiki/Public_procurement", "text": WIKI}])
    cp.analyse(session, base, use_web=False)
    assert base.copied_share > 0.95 and base.sources[0]["kind"] == "report"
    wk = next(s for s in base.sources if s["kind"] == "wikipedia")
    assert 0.1 < wk["share"] < 0.3
    cp.analyse(session, other, use_web=False)
    _load()
    out = run_detectors(session, ids=["K01", "K02"])
    assert out["K01"] == 2 and out["K02"] == 1
    segs = cp.highlighted(base)
    assert any(s["src"] is not None for s in segs)


def test_copypaste_probes_and_ai_signal():
    from engines import copypaste as cp
    t = "The quick evaluation of regional transport corridors was carried out across all islands in the programme period. " * 3
    ps = cp.probes(t)
    assert ps and all(len(p.split()) == 8 and not any(ch.isdigit() for ch in p) for p in ps)
    stock = ("It is important to note that the framework plays a crucial role. Furthermore, the holistic approach underscores the value. " * 20)
    assert cp.ai_likelihood(stock) > cp.ai_likelihood(_orig(2000) .replace(" plan ", ". Plan "))


def test_wikipedia_rate_limit_is_reported(monkeypatch):
    from engines import copypaste as cp
    monkeypatch.setattr("time.sleep", lambda s: None)
    t = httpx.MockTransport(lambda r: httpx.Response(429, headers={"retry-after": "1"}))
    st = {"ok": 0, "failed": 0}
    out = cp.wikipedia_sources(("A distinctive sentence about regional ferry demand across the islands in winter months. " * 5), transport=t, stats=st)
    assert out == [] and st["failed"] > 0


# ---------------------------------------------------------------- M6
def test_promise_extraction():
    from engines.promises import extract
    t = ("The government will build 40 new hospitals by 2030, backed by £3.7 billion. The Minister will visit Leeds on Friday. "
         "We will deliver 1.5 million homes in this parliament. The Secretary will set out plans for £2 billion by 2026.")
    ps = extract(t, date(2023, 1, 1))
    assert [p["count"] for p in ps] == [40, 1.5e6]
    assert ps[0]["deadline"] == date(2030, 12, 31) and ps[0]["amount"] == 3.7e9
    el = extract("Η κυβέρνηση θα κατασκευάσει 20 νέα σχολεία έως το 2026 με 300 εκατ. ευρώ.", date(2023, 1, 1), "el")
    assert el and el[0]["count"] == 20 and el[0]["amount"] == 3e8


def test_promise_status_reannounce_and_flags(session):
    from core.models import TextDoc
    from engines import promises
    session.add_all([TextDoc(id=1, source_key="st1", kind="statement", text="x"), TextDoc(id=2, source_key="st2", kind="statement", text="y")])
    session.flush()
    a = Promise(source_key="s1#0", country="GB", org="DHSC", said=date(2020, 1, 1), what="We will build 40 new hospitals by 2030",
                quote="We will build 40 new hospitals by 2030", count=40, count_noun="hospitals", deadline=date(2021, 1, 1), status="announced",
                checked_at=datetime(2024, 1, 1), statement_id=1)
    b = Promise(source_key="s2#0", country="GB", org="DHSC", said=date(2022, 5, 1), what="We will build 40 new hospitals across England by 2030",
                quote="…", count=40, count_noun="hospitals", deadline=date(2030, 12, 31), status="announced", statement_id=2)
    session.add_all([a, b])
    session.flush()
    assert promises.update_status(a, today=date(2023, 6, 1)) == "abandoned"
    assert promises.cluster_reannouncements(session) == 1 and a.times_announced == 2
    _load()
    out = run_detectors(session, ids=["R01", "R03"], ctx={"today": date(2023, 6, 1)})
    assert out == {"R01": 1, "R03": 1}


# ---------------------------------------------------------------- W1
def test_mirrorgap_spike_unit_price_and_gap(session):
    from engines import mirrorgap as mg
    for m in range(1, 13):
        session.add(TradeFlow(reporter="EU", partner="KG", product="854231", flow=2, freq="M", period=f"2021-{m:02d}", value_eur=100_000, qty_kg=10))
        session.add(TradeFlow(reporter="EU", partner="KG", product="854231", flow=2, freq="M", period=f"2024-{m:02d}", value_eur=1_500_000, qty_kg=150))
        session.add(TradeFlow(reporter="EU", partner="US", product="854231", flow=2, freq="M", period=f"2024-{m:02d}", value_eur=900_000, qty_kg=90))
    for p in ("CH", "JP", "KR"):
        session.add(TradeFlow(reporter="EU", partner=p, product="854231", flow=2, freq="M", period="2024-06", value_eur=2_000_000, qty_kg=200))
    session.add(TradeFlow(reporter="EU", partner="AE", product="854231", flow=2, freq="M", period="2024-06", value_eur=5_000_000, qty_kg=10))
    for i, imp in enumerate(["DE", "FR", "IT", "ES", "NL", "BE", "AT", "PL", "SE", "DK", "FI", "PT"]):
        session.add(TradeFlow(reporter="GR", partner=imp, product="27", flow=2, freq="A", period="2024", value_eur=100e6))
        session.add(TradeFlow(reporter=imp, partner="GR", product="27", flow=1, freq="A", period="2024", value_eur=(107e6 if i else 400e6)))
    session.flush()
    sp = [r for r in mg.transit_spikes(session) if r["flag"]]
    assert [(r["partner"], r["ratio"]) for r in sp] == [("KG", 15.0), ("AE", None)]   # AE: a new flow from zero (shown as "new")
    up = [r for r in mg.unit_prices(session, year="2024") if r["flag"]]
    assert up and up[0]["partner"] == "AE"
    gaps = [g for g in mg.mirror_gaps(session, "2024") if g["flag"]]
    assert len(gaps) == 1 and gaps[0]["importer"] == "DE"
    _load()
    assert run_detectors(session, ids=["MG01", "MG02", "MG03"]) == {"MG01": 1, "MG02": 2, "MG03": 1}


def test_mirrorgap_hs2022_code_uses_old_baseline(session):
    from engines import mirrorgap as mg
    for m in range(1, 13):   # 880730 exists only from 2022; in 2021 the same goods were 880330
        session.add(TradeFlow(reporter="EU", partner="AE", product="880330", flow=2, freq="M", period=f"2021-{m:02d}", value_eur=10e6))
        session.add(TradeFlow(reporter="EU", partner="AE", product="880730", flow=2, freq="M", period=f"2024-{m:02d}", value_eur=12e6))
    session.flush()
    rows = mg.transit_spikes(session)
    assert [(r["product"], r["ratio"], r["flag"]) for r in rows] == [("880730", 1.2, False)]   # not a "new" flow
    assert "880330" in rows[0]["baseline_note"]
    from core.models import Flag
    session.add(Flag(detector_id="MG02", detector_version="1.0", family="MG", fingerprint="old-false-spike", entity_ids=[], strength=0.5))
    session.flush()
    _load()
    run_detectors(session, ids=["MG02"])
    assert session.query(Flag).filter_by(detector_id="MG02").count() == 0    # withdrawn: the re-run no longer finds it


def test_comext_jsonstat_parse():
    from engines.mirrorgap import _jsonstat
    j = {"id": ["partner", "time"], "size": [2, 2], "value": {"0": 1.0, "3": 4.0},
         "dimension": {"partner": {"category": {"index": {"KG": 0, "AM": 1}}}, "time": {"category": {"index": {"2021-01": 0, "2021-02": 1}}}}}
    assert _jsonstat(j) == [({"partner": "KG", "time": "2021-01"}, 1.0), ({"partner": "AM", "time": "2021-02"}, 4.0)]


# ---------------------------------------------------------------- W5
def _load_sim(session, name, stuff=False, seed=0):
    from engines import elections as el
    rows = el.simulate_clean(n_regions=3, per_region=400, seed=seed)
    if stuff:
        rnd = random.Random(9)
        for r in rows:
            if r["region"] == "R1" and rnd.random() < 0.35:
                extra = int((r["registered"] - r["cast"]) * 0.9)          # ballot stuffing
                moved = int((r["B"] + r["C"]) * 0.7)                        # and votes moved to the winner
                r["cast"] += extra
                r["valid"] += extra
                r["A"] += extra + moved
                r["B"] -= int(r["B"] * 0.7)
                r["C"] = r["valid"] - r["A"] - r["B"]
            if r["region"] == "R2" and rnd.random() < 0.3:   # whole-percent turnout
                r["cast"] = round(r["registered"] * round(r["cast"] / r["registered"] * 100) / 100)
    el.load_csv(session, name, rows, {"region": "region", "station": "station", "registered": "registered", "cast": "cast", "valid": "valid", "parties": ["A", "B", "C"]})


def test_election_tests_clean_vs_stuffed(session):
    from engines import elections as el
    _load_sim(session, "clean", seed=4)
    _load_sim(session, "stuffed", stuff=True, seed=4)
    clean, stuffed = el.analyse(session, "clean", sims=30), el.analyse(session, "stuffed", sims=30)
    reg = {r["region"]: r for r in stuffed["regions"]}
    assert reg["R1"]["ef01"]["p"] < el.ALPHA and reg["R1"]["ef01"]["corr"] > 0.3
    assert reg["R2"]["ef02"]["p"] < el.ALPHA
    assert all(r["ef01"]["p"] > el.ALPHA for r in clean["regions"])
    assert all(r["ef02"]["p"] > el.ALPHA for r in clean["regions"])
    assert el._chi2_sf(16.919, 9) == pytest.approx(0.05, abs=0.002)
    assert el._poisson_sf(1000, 700.0) < 1e-20


# ---------------------------------------------------------------- W7
def test_profitshift_flags(session):
    from engines import profitshift as ps
    co = Entity(kind="company", canonical_name="Big Group")
    session.add(co)
    session.flush()
    rows = [("DEU", 300e6, 9000, 90e6), ("FRA", 200e6, 6000, 55e6), ("IRL", 600e6, 150, 10e6), ("CYM", 120e6, 5, 0.0)]
    for j, p, e, t in rows:
        session.add(CbcrRow(company="Big Group", company_id=co.id, year=2025, jurisdiction=j, profit=p, employees=e, tax_paid=t))
    session.flush()
    out = {d["jurisdiction"]: d for d in ps.analyse(session)}
    assert out["IRL"]["ps01"] and out["CYM"]["ps01"] and not out["DEU"]["ps01"]
    assert out["IRL"]["ps02"] is True and out["DEU"]["ps02"] is False
    assert ps.low_tax("DEU", 2025) is None and "no general" in ps.low_tax("CYM", 2025)
    _load()
    r = run_detectors(session, ids=["PS01", "PS02"])
    assert r["PS01"] == 2 and r["PS02"] >= 1


# ---------------------------------------------------------------- W6
def test_property_ocod_and_flags(session, tmp_path):
    from engines import property as prop
    p = tmp_path / "OCOD_FULL_2026_11.csv"
    p.write_text("Title Number,Tenure,Property Address,District,County,Region,Postcode,Multiple Address Indicator,Price Paid,Proprietor Name (1),"
                 "Company Registration No. (1),Proprietorship Category (1),Country Incorporated (1),Date Proprietor Added\n"
                 "NGL1,Freehold,1 High St,WESTMINSTER,GL,London,SW1A 1AA,N,\"12,000,000\",ALPHA HOLDINGS LIMITED,123,Limited Company,BRITISH VIRGIN ISLANDS,01-02-2019\n"
                 "NGL2,Leasehold,2 Low Rd,CAMDEN,GL,London,NW1 2BB,N,,BETA SA,,Corporate Body,FRANCE,05-06-2020\n")
    assert prop.load_ocod(session, p) == 2
    pt = session.query(PropertyTitle).filter_by(title_number="NGL1").one()
    assert pt.price_paid == 12e6 and pt.owner_country == "BRITISH VIRGIN ISLANDS"
    pt.beneficial_owners = []
    pp = tmp_path / "pp-2019.csv"
    pp.write_text("\n".join(f'"{{x{i}}}","{900000 + i * 1000}","2019-03-0{1 + i % 8} 00:00","SW1A 1AB","F","N","L"' for i in range(30)))
    prop.load_price_paid(session, pp)
    assert prop.price_check(session, pt)["ratio"] > 10
    _load()
    r = run_detectors(session, ids=["DP02", "DP03"])
    assert r == {"DP02": 1, "DP03": 1}


# ---------------------------------------------------------------- W2
def test_plumes_cluster_and_claims(session):
    from engines import plumes as pl
    for i in range(4):
        session.add(Plume(plume_id=f"p{i}", source="carbonmapper", gas="CH4", lat=40.0 + i * 0.001, lon=20.0, at=datetime(2025, 1, 1 + i * 7),
                          rate_kg_h=800, operator="Fossil Gas Company S.A."))
    session.add(Plume(plume_id="far", source="carbonmapper", gas="CH4", lat=45.0, lon=10.0, at=datetime(2025, 1, 1), rate_kg_h=900))
    session.add(ClimateClaim(company="Fossil Gas Company", company_norm=pl._norm("Fossil Gas Company"), source="SBTi", kind="net_zero",
                             status="Committed", target_year=2050, quote="Fossil Gas Company commits to reach net-zero by 2050"))
    session.flush()
    assert pl.cluster_sources(session) == 2
    r = pl.leaks_vs_claims(session)
    assert len(r) == 1 and r[0]["days"] == 4 and r[0]["company"] == "Fossil Gas Company"
    assert pl.claims_from_text(session, "X Corp", "We are committed to reach net zero by 2040 across operations.")
    _load()
    assert run_detectors(session, ids=["CP01"])["CP01"] == 1


# ---------------------------------------------------------------- W8
def test_doubledip_candidates(session):
    from engines import doubledip as dd
    desc = ("Rehabilitation of the water supply network in Cahul town, replacing 12 km of pipes and building a new pumping station "
            "with reservoir to serve 30,000 residents, including metering and a tariff study. ")
    session.add_all([
        AidProject(source="iati", ref="a", funder="Donor A", funder_group="AA", country="MD", title="Cahul water supply rehabilitation", description=desc * 2,
                   start=date(2021, 1, 1), end=date(2023, 12, 31), amount_eur=5e6, place="Cahul, Moldova"),
        AidProject(source="worldbank", ref="b", funder="World Bank", funder_group="WB", country="MD", title="Cahul water supply rehabilitation project",
                   description=desc * 2, start=date(2022, 6, 1), end=date(2025, 12, 31), amount_eur=7e6, place="Cahul"),
        AidProject(source="iati", ref="c", funder="Donor A", funder_group="AA", country="MD", title="Teacher training", description="Training teachers in digital skills " * 20,
                   start=date(2021, 1, 1), end=date(2022, 1, 1), amount_eur=1e6, place="Chisinau")])
    session.flush()
    c = dd.candidates(session, "MD", min_sim=0.6)
    assert len(c) == 1 and c[0]["same_place"]
    _load()
    assert run_detectors(session, ids=["DD01"])["DD01"] == 1


# ---------------------------------------------------------------- M7
def test_risk_walk_forward_and_forecast(session):
    from engines import risk
    rnd = random.Random(2)
    rows = []
    for b in range(60):
        bad = b % 4 == 0
        for k in range(36):
            m = date(2023 + k // 12, k % 12 + 1, 1)
            rate = 0.7 if bad else 0.15
            rows.append({"buyer_id": b, "buyer": f"B{b}", "city": None, "country": "GR", "month": m, "flag_rate_12m": rate + rnd.uniform(-.1, .1),
                         "flags_12m": 5, "contracts_3m": 4, "log_value_3m": 10.0, "growth": 1.0, "direct_share_12m": rnd.random(), "urgent_share_12m": 0.0,
                         "eu_funds_6m": 0.0, "election_6m": 0, "leader_change_6m": 0, "month_of_year": m.month, "n_next": 6,
                         "target": min(1, max(0, rate + rnd.uniform(-.2, .2)))})
    wf = risk.walk_forward(rows)
    assert wf["windows"] and wf["mean_spearman_chosen"] > 0.4 and wf["mean_lift_top10_chosen"] > 1.5
    for b in range(60):
        session.add(Entity(id=1000 + b, kind="public_body", canonical_name=f"B{b}"))
    for r in rows:
        r["buyer_id"] += 1000
        r["month"] = r["month"] - timedelta(days=365 * 2)
    session.flush()
    assert risk.forecast(session, rows, weight=0.5) == 60
    from core.models import RiskForecast
    top = session.query(RiskForecast).order_by(RiskForecast.predicted.desc()).first()
    assert top.level == "high" and top.reasons and (top.buyer_id - 1000) % 4 == 0


# ---------------------------------------------------------------- M8
def _photo(lat, lon, when, color=(120, 150, 200), seed=0):
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(seed)
    base = np.array(color, dtype=np.int16)[None, None, :] + rng.integers(-60, 60, (24, 32, 1))
    im = Image.fromarray(np.clip(base, 0, 255).astype("uint8")).resize((320, 240))
    ex = im.getexif()
    ex[0x0132] = when.strftime("%Y:%m:%d %H:%M:%S")
    gps = {1: "N" if lat >= 0 else "S", 2: (abs(int(lat)), int(abs(lat) % 1 * 60), (abs(lat) * 3600) % 60), 3: "E", 4: (int(lon), int(lon % 1 * 60), (lon * 3600) % 60)}
    ex[0x8825] = gps
    b = io.BytesIO()
    im.save(b, "JPEG", exif=ex)
    return b.getvalue()


def test_citizen_flow(session, monkeypatch):
    from engines import citizen
    from engines.geotruth import report
    monkeypatch.setattr(report, "weather", lambda *a, **k: None)
    site = ProjectSite(name="Κατασκευή γέφυρας στον ποταμό", lat=38.0, lon=23.7, shared_point=1)
    session.add(site)
    session.flush()
    f = Flag(detector_id="G01", detector_version="1", family="G", fingerprint="x", entity_ids=[], refs={"site": site.id}, strength=0.5, metrics={})
    session.add(f)
    session.flush()
    assert citizen.create_tasks(session) == 1
    t = session.query(CitizenTask).one()
    now = datetime(2026, 6, 10, 12, 0)
    users = [citizen.join(session, f"u{i}", 38.004, 23.704)[0] for i in range(3)]
    assert users[0].area_lat == 38.0 and citizen.tasks_near(session, users[0]) == [t]
    far = citizen.submit(session, users[0], t, _photo(38.2, 23.7, now + timedelta(hours=3), seed=99), "built", now=now)
    assert not far.accepted and "m from the site" in far.reasons[0]
    for i, u in enumerate(users):
        ph = citizen.submit(session, u, t, _photo(38.0005, 23.7004, now + timedelta(hours=3), seed=10 + i), "nothing", now=now)
        assert ph.accepted, ph.reasons
    dup = citizen.submit(session, users[0], t, _photo(38.0005, 23.7004, now + timedelta(hours=3), seed=10), "nothing", now=now)
    assert not dup.accepted
    assert t.status == "verified" and t.label == "nothing" and f.metrics["ground_truth"]["photos"] == 3
    assert citizen.reputation(users[0]) < citizen.reputation(users[1])


def test_blur_strips_metadata():
    from engines import citizen
    jpg = _photo(38.0, 23.7, datetime(2026, 1, 1, 12))
    out, n = citizen.blur(jpg)
    from PIL import Image
    assert not Image.open(io.BytesIO(out)).getexif()


# ---------------------------------------------------------------- API
def test_watchdog_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from core import db
    url = f"sqlite:///{tmp_path / 'w.db'}"
    db.init_db(url)
    s = db.make_session(url)
    _fill_prices(s)
    s.commit()
    from engines import fairprice
    fairprice.fit(s, "laptop")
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
    c = TestClient(appmod.app)
    try:
        for p in ("/tools/watchdog", "/tools/fair-price", "/tools/copy-paste", "/tools/promises", "/tools/mirror-gap", "/tools/elections",
                  "/tools/profit-shift", "/tools/property", "/tools/plumes", "/tools/double-dip", "/tools/risk", "/tools/citizen-check"):
            assert c.get(p).status_code == 200, p
        idx = c.get("/api/fairprice/index?cat=laptop").json()
        assert idx["rows"][0]["key"] == "DE"
        top = c.get("/api/fairprice/top?cat=laptop").json()
        assert top["rows"][0]["unit_price"] == 3200
        o = c.get(f"/api/fairprice/obs/{top['rows'][0]['id']}").json()
        assert o["comparables"] and o["n_comp"] >= 15
        for p in ("/api/copypaste/reports", "/api/promises", "/api/mirrorgap", "/api/elections", "/api/profitshift", "/api/property", "/api/plumes",
                  "/api/doubledip?country=MD", "/api/risk", "/api/citizen/tasks"):
            assert c.get(p).status_code == 200, p
        assert c.post("/api/citizen/join", json={"lat": 38, "lon": 23, "consent": False}).status_code == 400
        j = c.post("/api/citizen/join", json={"lat": 38.123, "lon": 23.456, "consent": True}).json()
        me = c.get("/api/citizen/me", headers={"x-citizen-token": j["token"]}).json()
        assert me["points"] == 0 and c.get("/api/citizen/me", headers={"x-citizen-token": "nope"}).status_code == 401
    finally:
        appmod.app.dependency_overrides.clear()
    assert json is not None and Contract is not None and ElectionStation is not None
