from datetime import date, timedelta

import httpx
import pytest

from core import netsafe
from core.normalize import email_domain, name_latin, phone_e164, postcode
from core.translit import to_latin


# ---------------- normalisation ----------------
def test_transliteration_and_suffixes():
    assert to_latin("Αθήνα") == "athina"
    assert to_latin("Ευαγγελία") == "evangelia"
    assert name_latin("ΤΕΧΝΙΚΗ ΕΤΑΙΡΕΙΑ ΑΘΗΝΩΝ Α.Ε.") == "techniki etaireia athinon"
    assert name_latin("ООО Ромашка") == "romashka"
    assert name_latin("Domiki Attikis S.A.") == name_latin("ΔΟΜΙΚΗ ΑΤΤΙΚΗΣ Α.Ε.") == "domiki attikis"
    assert name_latin("Smith & Sons Ltd") == "smith and sons"
    assert phone_e164("210 555 0000", "GR") == "+302105550000"
    assert email_domain("info@gmail.com") is None and email_domain("a@acme.gr") == "acme.gr"
    assert postcode("Panepistimiou 10, 106 71 Athina", "GR") == "10671"


# ---------------- SSRF protection ----------------
@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://169.254.169.254/latest/meta-data/", "http://[::1]/", "http://localhost/",
    "http://2130706433/", "http://0x7f.0.0.1/", "http://10.0.0.5/", "http://192.168.1.1/", "http://100.64.0.1/",
    "file:///etc/passwd", "gopher://example.com/", "http://example.com:22/", "http://user:pw@example.com/",
    "http://printer.local/", "http://[::ffff:127.0.0.1]/", "http://0.0.0.0/",
])
def test_check_url_blocks(url):
    with pytest.raises(netsafe.BlockedURL):
        netsafe.check_url(url)


def test_resolver_any_private_answer_blocks():
    with pytest.raises(netsafe.BlockedURL):
        netsafe.resolve_public("evil.example", 80, resolver=lambda h, p: ["93.184.216.34", "10.1.2.3"])
    assert netsafe.resolve_public("ok.example", 80, resolver=lambda h, p: ["93.184.216.34"]) == ["93.184.216.34"]


def test_redirect_to_metadata_refused_and_size_cap():
    def handler(req):
        if req.url.host == "short.example":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"})
        if req.url.host == "big.example":
            return httpx.Response(200, content=b"x" * 5000)
        return httpx.Response(404)
    t = httpx.MockTransport(handler)
    pub = lambda h, p: ["93.184.216.34"]  # noqa: E731
    with pytest.raises(netsafe.BlockedURL):
        netsafe.fetch("http://short.example/a", transport=t, resolver=pub)
    r = netsafe.fetch("http://big.example/", transport=t, resolver=pub, max_bytes=1000)
    assert r.truncated and len(r.body) == 1000 and r.status == 200


# ---------------- archive ----------------
def test_archive_dedupe_and_verify(session):
    from core.archive import archive_bytes, verify
    d1 = archive_bytes(session, b"decision 123", url="https://diavgeia.gov.gr/doc/1", source="diavgeia")
    d2 = archive_bytes(session, b"decision 123", url="https://diavgeia.gov.gr/doc/1", source="diavgeia")
    assert d1.id == d2.id and verify(d1) and len(d1.sha256) == 64


# ---------------- entity resolution ----------------
def test_entity_resolution_scenarios(session, synth):
    from core.models import Entity, MatchCandidate
    from core.resolve import resolve, undo_merge
    stats = resolve(session)
    cl = dict(session.query(Entity.id, Entity.cluster_id).all())
    for a, b in synth["er_merge"]:
        assert cl[a] == cl[b], "should auto-merge"
    for a, b in synth["er_person_merge"]:
        assert cl[a] == cl[b], "person with official dob + same office should merge"
    for a, b in synth["er_no_merge"]:
        assert cl[a] != cl[b], "people must never merge on name alone"
    pend = {(c.a_id, c.b_id) for c in session.query(MatchCandidate).filter_by(status="pending")}
    assert synth["er_review"][0] in pend
    # undo works and restores the clusters
    from core.models import MergeLog
    m = session.query(MergeLog).first()
    assert undo_merge(session, m.id, "test")
    cl2 = dict(session.query(Entity.id, Entity.cluster_id).all())
    assert any(cl2[e] != m.kept_cluster for e in m.moved_entity_ids)
    assert stats["merged"] >= 3


# ---------------- graph ----------------
def test_graph_paths_cycles_communities(session, synth):
    from core.graph import Graph, ownership_cycles
    link = synth["politician_link"]
    g = Graph(session, types=["officer_of", "declared_relative_of", "owner_of"])
    paths = g.paths(link["person"], link["company"], max_hops=2)
    assert paths and len(paths[0]) == 2 and paths[0][0]["type"] == "declared_relative_of"
    cyc = ownership_cycles(session)
    assert any(set(c) == set(synth["ownership_cycle"]) for c in cyc)
    assert g.communities()


# ---------------- scoring ----------------
def test_scoring_rules():
    from core.scoring import score, tier
    s, fams = score([{"detector_id": "T08", "family": "T", "strength": 0.8}])
    assert s == 80.0 and tier(s, fams) == "watch"  # one family can't reach high
    s2, f2 = score([{"detector_id": "T08", "family": "T", "strength": 0.8},
                    {"detector_id": "C01", "family": "C", "strength": 0.7}])
    assert round(s2, 1) == round(100 * (1 - 0.2 * (1 - 0.42)), 1) and tier(s2, f2) == "critical"
    many = [{"detector_id": "T01", "family": "T", "strength": 0.5}] * 5
    s3, _ = score(many)
    assert s3 == round(100 * (1 - (1 - 0.3) ** 2), 1)  # capped at 2 per family
    s4, f4 = score([{"detector_id": "T08", "family": "T", "strength": 1.0}, {"detector_id": "X01", "family": "X", "strength": 0.2}])
    assert tier(s4, f4) == "watch"  # X is supporting only


# ---------------- cases, alerts, review ----------------
def _fake_tg():
    sent = []

    def h(req):
        sent.append(req.read().decode())
        return httpx.Response(200, json={"ok": True})
    return httpx.MockTransport(h), sent


def test_cases_alerts_and_two_person_rule(session, synth, monkeypatch):
    from core import review as rv
    from core.alerts import Channels
    from core.cases import build_cases
    from core.models import AuditLog, Flag, Watchlist
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    link = synth["politician_link"]
    today = date(2024, 1, 1)
    session.add_all([
        Flag(detector_id="P01", family="P", detector_version="1", fingerprint="a", entity_ids=[link["person"], link["company"]],
             strength=0.8, summary="Mayor's declared relative runs the winning firm", event_date=today - timedelta(days=70)),
        Flag(detector_id="T01", family="T", detector_version="1", fingerprint="b", entity_ids=[link["company"]],
             strength=0.5, summary="Single bidder", event_date=today - timedelta(days=70), value_eur=440000),
    ])
    session.add(Watchlist(owner="kozi", kind="any", value="*", min_tier="high", triggers=["case_tier"],
                          channels={"telegram": "123"}))
    session.flush()
    t, sent = _fake_tg()
    changes = build_cases(session, today=today, channels=Channels(transport=t))
    assert changes and changes[0][2] == "critical"
    assert len(sent) == 1 and "CRITICAL" in sent[0]
    build_cases(session, today=today, channels=Channels(transport=t))
    assert len(sent) == 1  # no duplicate alert
    case = changes[0][0]
    assert case.names_person
    rv.act(session, case.id, "alice", "confirm")
    with pytest.raises(rv.ReviewError):
        rv.act(session, case.id, "alice", "publish")
    with pytest.raises(rv.ReviewError):
        rv.act(session, case.id, "alice", "confirm")
    rv.act(session, case.id, "bob", "confirm")
    rv.act(session, case.id, "bob", "publish")
    assert case.status == "published"
    with pytest.raises(rv.ReviewError):
        rv.act(session, case.id, "bob", "dismiss")  # dismiss needs a reason
    assert session.query(AuditLog).filter(AuditLog.action.like("case_%")).count() == 3


# ---------------- health ----------------
def test_health_failures_silence_and_format_change(session, monkeypatch):
    from core import health
    from core.alerts import Channels
    from core.models import SourceHealth, now
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_ADMIN_CHAT_ID", "1")
    t, sent = _fake_tg()
    ch = Channels(transport=t)
    with health.tracked(session, "ted", ch, expected_interval_s=3600) as run:
        run.n_records, run.sample = 10, {"a": 1, "b": 2}
    health.record_ok(session, "ted", 12, {"a": 1, "c": 2}, ch)  # field set changed
    assert session.get(SourceHealth, "ted").status == "changed" and "format changed" in sent[-1]
    with pytest.raises(ValueError):
        with health.tracked(session, "diavgeia", ch, expected_interval_s=3600):
            raise ValueError("HTTP 500")
    assert "failed" in sent[-1]
    probs = health.check(session, ch, at=now() + timedelta(hours=5))
    assert ("ted", "silent") in probs
    n = len(sent)
    health.check(session, ch, at=now() + timedelta(hours=5))
    assert len(sent) == n  # once per day
    assert "new records" in health.daily_summary(session, ch, send=False)


def test_exact_name_group_merge_and_undo(session):
    from core.models import Entity, MergeLog
    from core.resolve import resolve, undo_merge, upsert_entity
    a = upsert_entity(session, "public_body", "Δήμος Αλμυρού", "GR")
    b = upsert_entity(session, "public_body", "ΔΗΜΟΣ ΑΛΜΥΡΟΥ", "GR")
    c = upsert_entity(session, "public_body", "Dimos Almyrou", "GR")
    d = upsert_entity(session, "public_body", "Δήμος Αλμυρού", "CY")  # other country: never
    resolve(session)
    assert len({a.cluster_id, b.cluster_id, c.cluster_id}) == 1 and d.cluster_id != a.cluster_id
    log = session.query(MergeLog).one()
    assert undo_merge(session, log.id, "test")
    session.expire_all()
    assert len({session.get(Entity, x.id).cluster_id for x in (a, b, c)}) == 3


def test_generic_unit_names_in_different_cities_stay_apart(session):
    from core.resolve import resolve, upsert_entity
    a = upsert_entity(session, "public_body", "Τμήμα Περιβάλλοντος", "GR", attrs={"city": "Χανιά"})
    b = upsert_entity(session, "public_body", "Τμήμα Περιβάλλοντος", "GR", attrs={"city": "Λάρισα"})
    resolve(session)
    assert a.cluster_id != b.cluster_id
