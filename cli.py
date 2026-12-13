"""Suite command line.  python -m cli <command> [args]
Commands: migrate, init-db, reviewer-add NAME [--role admin], health-check, daily-summary, alert-test,
resolve, run-detectors [IDS], rescore, synth, worker, serve."""
import argparse
import sys

from core import config


def _session():
    from core.db import make_session
    return make_session()


def cmd_migrate(a):
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(config.ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(config.ROOT / "migrations"))
    command.upgrade(cfg, "head")
    print("migrated")


def cmd_init_db(a):
    from core.db import init_db
    init_db()
    print("tables created")


def cmd_reviewer_add(a):
    from core.models import Reviewer
    from web.auth import hash_token, new_token
    s = _session()
    if s.query(Reviewer).filter_by(name=a.name).first():
        sys.exit(f"reviewer {a.name} exists; use reviewer-reset")
    tok = new_token()
    s.add(Reviewer(name=a.name, token_hash=hash_token(tok), role=a.role, active=True))
    s.commit()
    # shown once, only to whoever runs this on the server; never stored in clear
    print(f"reviewer {a.name} added. Login token (shown once, keep it safe):\n{tok}")


def cmd_reviewer_reset(a):
    from core.models import Reviewer
    from web.auth import hash_token, new_token
    s = _session()
    r = s.query(Reviewer).filter_by(name=a.name).one()
    tok = new_token()
    r.token_hash, r.active = hash_token(tok), True
    s.commit()
    print(f"new token for {a.name} (shown once):\n{tok}")


def cmd_health_check(a):
    from core import health
    s = _session()
    probs = health.check(s)
    s.commit()
    print("ok" if not probs else "\n".join(f"{src}: {p}" for src, p in probs))


def cmd_daily_summary(a):
    from core import health
    s = _session()
    print(health.daily_summary(s, send=not a.dry))
    s.commit()


def cmd_alert_test(a):
    from core.alerts import notify_admin
    if not config.has("TELEGRAM_BOT_TOKEN") or not config.has("TELEGRAM_ADMIN_CHAT_ID"):
        sys.exit("TELEGRAM_BOT_TOKEN / TELEGRAM_ADMIN_CHAT_ID not set in .env — add them and retry")
    ok = notify_admin(f"Suite test alert from {config.DOMAIN or 'server'}: alerts work.")
    print("sent" if ok else "failed (check the token and chat id)")


def cmd_resolve(a):
    from core.resolve import resolve
    s = _session()
    print(resolve(s))
    s.commit()


def cmd_run_detectors(a):
    from core.pipeline import load_detectors
    from detectors.base import run_detectors
    load_detectors()
    s = _session()
    ids = a.ids.split(",") if a.ids else None
    print(run_detectors(s, ids=ids))
    s.commit()


def cmd_rescore(a):
    from core.cases import build_cases
    s = _session()
    ch = build_cases(s, alert=not a.quiet)
    s.commit()
    print(f"{len(ch)} cases changed tier")


def cmd_synth(a):
    from core.db import init_db
    from tests.synthetic import build
    init_db()
    s = _session()
    build(s)
    s.commit()
    print("synthetic data loaded")


def cmd_worker(a):
    from redis import Redis
    from rq import Queue, Worker
    r = Redis.from_url(config.get("REDIS_URL", "redis://localhost:6379/0"))
    qs = [Queue(n, connection=r) for n in (a.queues or "high,default,low").split(",")]
    Worker(qs, connection=r).work()


def cmd_lists_refresh(a):
    from engines.linkcheck.lists import refresh
    s = _session()
    print(refresh(s, tranco=a.tranco))
    s.commit()


def cmd_moneyfinder_check(a):
    from core.alerts import notify_admin
    from products.shield.moneyfinder.api import check_links
    bad = [b for b in check_links() if "403" not in b[2]]  # 403 = the site blocks servers; still a valid link
    msg = "Money Finder: all links OK" if not bad else "Money Finder broken links:\n" + "\n".join(f"{n}: {u} ({e})" for n, u, e in bad)
    print(msg)
    if bad:
        notify_admin(msg)


def cmd_company_sync(a):
    """Daily: GLEIF records changed since yesterday for the configured countries (COMPANY_SYNC_COUNTRIES, default GR,CY)."""
    from datetime import date, timedelta
    from core import health
    from core.resolve import resolve
    from ingest import gleif
    s = _session()
    since = a.since or (date.today() - timedelta(days=2)).isoformat()
    for cc in (config.get("COMPANY_SYNC_COUNTRIES") or "GR,CY").split(","):
        with health.tracked(s, f"gleif:{cc}", expected_interval_s=2 * 86400) as run:
            run.n_records = gleif.sync_country(s, cc.strip(), since=since, max_pages=a.max_pages)
            s.commit()
    print(resolve(s))
    s.commit()


def cmd_icij_load(a):
    from core import health
    from ingest import icij
    s = _session()
    with health.tracked(s, "icij", expected_interval_s=8 * 86400) as run:
        c = icij.load(s)
        run.n_records = sum(c.values())
    s.commit()
    print(c)


def cmd_sanctions_load(a):
    from core import health
    from ingest import opensanctions
    s = _session()
    with health.tracked(s, "opensanctions", expected_interval_s=2 * 86400) as run:
        run.n_records = opensanctions.load_bulk(s)
    s.commit()
    print("loaded", run.n_records)


def _state(name):
    import json
    p = config.DATA_DIR / "state" / f"{name}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p, (json.loads(p.read_text()) if p.exists() else {})


def _save_state(p, d):
    import json
    p.write_text(json.dumps(d, default=str))


def cmd_diavgeia_sync(a):
    """Hourly: everything submitted since the last run (10-minute overlap)."""
    from datetime import datetime, timedelta
    from core import health
    from ingest import diavgeia
    p, st = _state("diavgeia")
    end = datetime.now()
    start = datetime.fromisoformat(st["last_end"]) - timedelta(minutes=10) if st.get("last_end") else end - timedelta(hours=a.hours)
    s = _session()
    with health.tracked(s, "diavgeia", expected_interval_s=3 * 3600) as run:
        out = diavgeia.sync_window(s, start, end)
        run.n_records = sum(out.values())
        run.sample = {"types": sorted(out)}
    s.commit()
    _save_state(p, {"last_end": end.isoformat(), "last": out})
    print(out)


def cmd_diavgeia_backfill(a):
    """Resumable day-by-day backfill by issue date: python -m cli diavgeia-backfill --from 2021-01-01"""
    from datetime import date, timedelta
    from ingest import diavgeia
    p, st = _state("diavgeia_backfill")
    day = date.fromisoformat(st.get("next") or a.start)
    stop = date.fromisoformat(a.end) if a.end else date.today()
    types = a.types.split(",") if a.types else diavgeia.TYPES
    s = _session()
    while day <= stop:
        out = diavgeia.sync(s, day, day, types=types, by="issue")
        print(day, out, flush=True)
        day += timedelta(days=1)
        _save_state(p, {"next": day.isoformat()})


def cmd_ted_sync(a):
    from datetime import date, timedelta
    from core import health
    from ingest import ted
    s = _session()
    start = date.fromisoformat(a.start) if a.start else date.today() - timedelta(days=a.days)
    end = date.fromisoformat(a.end) if a.end else date.today()
    with health.tracked(s, "ted", expected_interval_s=2 * 86400) as run:
        out = {}
        cur = start
        while cur <= end:  # month windows keep each query under TED's 15,000-result cap
            nxt = min(end, (cur.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1))
            for k, v in ted.sync(s, cur, nxt).items():
                out[k] = out.get(k, 0) + v
            cur = nxt + timedelta(days=1)
        run.n_records = sum(out.values())
    s.commit()
    print(out)


def cmd_m4_recheck(a):
    from core import health
    from engines.silentedits import due, recheck
    s = _session()
    with health.tracked(s, "m4", expected_interval_s=2 * 86400) as run:
        out = recheck(s, rows=due(s, limit=a.limit))
        run.n_records = out["checked"]
    s.commit()
    print(out)


def cmd_docs_xray(a):
    """O2: fetch + read metadata for decisions that appear in flags (most important first), then a daily sample."""
    from core.models import DocMeta, Flag, PublicDecision
    from engines.docxray import fetch_and_extract
    s = _session()
    want = []
    for f in s.query(Flag).order_by(Flag.strength.desc()).limit(5000):
        d = (f.refs or {}).get("decision")
        if d and d.startswith("diavgeia:"):
            want.append(d)
    from core.models import Contract
    for f in s.query(Flag).order_by(Flag.strength.desc()).limit(5000):
        cid = (f.refs or {}).get("contract")
        if cid:
            c = s.get(Contract, cid)
            if c and (c.source_key or "").startswith("diavgeia:"):
                want.append(c.source_key)
    want += [d.id for d in s.query(PublicDecision).filter(PublicDecision.source == "diavgeia").order_by(PublicDecision.first_seen.desc()).limit(a.limit)]
    n = 0
    for pid in dict.fromkeys(want):
        row = s.get(PublicDecision, pid)
        if not row or (row.fields or {}).get("pdf_doc_id") and s.get(DocMeta, row.fields["pdf_doc_id"]):
            continue
        try:
            fetch_and_extract(s, pid.split(":", 1)[1])
            s.commit()
            n += 1
        except Exception as e:  # noqa: BLE001
            s.rollback()
            print("skip", pid, type(e).__name__)
        if n >= a.limit:
            break
    print("x-rayed", n)


def cmd_integrity_run(a):
    """resolve -> all detectors -> cases (alerts on tier rises)."""
    from core.cases import build_cases
    from core.pipeline import load_detectors
    from core.resolve import resolve
    from detectors.base import run_detectors
    s = _session()
    print("resolve", resolve(s))
    s.commit()
    load_detectors()
    print("detectors", run_detectors(s, ctx={}))
    s.commit()
    ch = build_cases(s, alert=not a.quiet)
    s.commit()
    print(f"cases changed tier: {len(ch)}")


def cmd_backtest_org(a):
    """Backtest: ingest one Diavgeia organisation's procurement history (+ its TED notices), run the detectors,
    and write a report of what lights up: data/reports/backtest-<org>.md"""
    from collections import Counter
    from datetime import date
    from core.models import Contract, Entity, Flag, Identifier
    from engines.integrity.report import case_rows
    from ingest import diavgeia
    s = _session()
    out = {}
    for y in range(int(a.start[:4]), int(a.end[:4]) + 1):
        r = diavgeia.sync(s, date(y, 1, 1), date(y, 12, 31), types=["Δ.2.1", "Δ.1", "Δ.2.2", "Β.2.1", "Β.2.2"], by="issue", org=a.org)
        out[y] = r
        print(y, r, flush=True)
    body = s.query(Entity).join(Identifier, Identifier.entity_id == Entity.id) \
        .filter(Identifier.scheme == "diavgeia_org", Identifier.value == a.org).first()
    if body is None:
        print("organisation not found in data")
        return
    cmd_integrity_run(type("A", (), {"quiet": True})())
    bid = body.cluster_id
    cons = s.query(Contract).filter(Contract.buyer_id.in_([e.id for e in s.query(Entity).filter_by(cluster_id=bid)])).all()
    flags = [f for f in s.query(Flag) if bid in (f.entity_ids or []) or ((f.refs or {}).get("contract") in {c.id for c in cons})]
    by_det = Counter(f.detector_id for f in flags)
    lines = [f"# Backtest: {body.canonical_name}", "", f"Data: Diavgeia {a.start} to {a.end} (organisation {a.org}).", "",
             f"- contracts/awards ingested: {len(cons)} (total €{sum(c.value_eur or 0 for c in cons):,.0f})",
             f"- flags touching this buyer: {len(flags)}", "", "## Flags by detector", ""]
    lines += [f"- {k}: {v}" for k, v in by_det.most_common()]
    lines += ["", "## Strongest flags", ""]
    for f in sorted(flags, key=lambda f: -f.strength)[:25]:
        lines.append(f"- **{f.detector_id}** ({f.strength}) {f.summary}")
    known = [k.strip() for k in (a.known or "").split(",") if k.strip()]
    if known:
        lines += ["", "## Known names", ""]
        for k in known:
            hit = [e for e in s.query(Entity).filter(Entity.canonical_name.ilike(f"%{k}%")).limit(5)]
            fl = [f for f in flags if any(e.cluster_id in (f.entity_ids or []) for e in hit)]
            lines.append(f"- {k}: {'found' if hit else 'not in data'}; flags: {', '.join(sorted({f.detector_id for f in fl})) or 'none'}")
    lines += ["", "## Cases", ""] + [f"- {r}" for r in case_rows(s, entity=bid)[:20]]
    p = config.DATA_DIR / "reports" / f"backtest-{a.org}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines))
    print(p)


def cmd_review_batch(a):
    """Write the top-N cases as a review sheet for the reviewers: data/reports/review-batch-<date>.md + .csv"""
    from engines.integrity.report import review_batch
    md, csv_path = review_batch(_session(), n=a.n, base_url=f"https://{config.DOMAIN}")
    print(md, csv_path)


def cmd_power_sync(a):
    """Phase 4 public-official sources. Each source is skipped (and logged) when its key is missing or it fails."""
    import logging
    s = _session()
    log = logging.getLogger("power-sync")
    want = set((a.only or "wikidata,howtheyvote,uk,congress,stock,eu-tr").split(","))
    steps = []
    if "wikidata" in want:
        from ingest import wikidata
        steps += [(f"wikidata:{c}", lambda c=c: wikidata.load(s, c, since=a.since)) for c in ("GR", "CY")]
    if "howtheyvote" in want:
        from ingest import howtheyvote
        from datetime import date as _date
        steps.append(("howtheyvote", lambda: howtheyvote.sync(s, since=_date(max(a.since, 2024), 7, 16) if a.since <= 2024 else _date(a.since, 1, 1),
                                                              max_pages=a.htv_pages)))
    if "uk" in want:
        from ingest import uk_parliament
        steps.append(("uk-members", lambda: uk_parliament.load_members(s)))
    if "congress" in want:
        from ingest import congress
        steps += [("congress-members", lambda: congress.load_members(s)), ("congress-meetings", lambda: congress.load_committee_meetings(s))]
    if "stock" in want:
        from datetime import date
        from ingest import stock_act
        steps.append(("house-ptr", lambda: stock_act.load_year(s, date.today().year, limit=a.ptr_limit)))
        steps.append(("trade-sectors", lambda: stock_act.enrich_sectors(s)))  # SEC SIC codes; needs SEC_USER_AGENT
    if "eu-tr" in want:
        from ingest import eu_transparency
        steps.append(("eu-transparency", lambda: eu_transparency.load(s, countries={"GR", "CY"} if not a.all_tr else None)))
    for name, fn in steps:
        try:
            r = fn()
            print(name, len(r) if isinstance(r, list) else r)
            s.commit()
        except Exception as e:  # noqa: BLE001
            s.rollback()
            log.warning("%s failed: %s", name, e)
            print(name, "FAILED", type(e).__name__, str(e)[:200])


def cmd_person_audit(a):
    """Sample person merges for the two-person check (done-when: no wrong merge in 200)."""
    from engines.power.audit import sample
    path = sample(_session(), n=a.n)
    print(path)


def cmd_power_pages(a):
    from engines.power.profile import best_profiles
    for p in best_profiles(_session(), n=a.n):
        print(p["id"], p["name"], p["completeness"], p["sources"])


def cmd_lobby_sync(a):
    """M1 inputs: Have Your Say feedback for the given initiatives (or publications) and EP documents with amendments."""
    from ingest import ep_amendments, haveyoursay
    s = _session()
    for i in filter(None, (a.initiatives or "").split(",")):
        print("initiative", i, haveyoursay.load_initiative(s, int(i), attachments=not a.no_attachments))
        s.commit()
    for p_ in filter(None, (a.publications or "").split(",")):
        print("publication", p_, haveyoursay.load_publication(s, int(p_), ref=a.ref, attachments=not a.no_attachments))
        s.commit()
    for d in filter(None, (a.ep_docs or "").split(",")):
        print("ep", d, ep_amendments.load_document(s, d))
        s.commit()


def cmd_social_sync(a):
    """M9: discover candidate accounts (weekly), fetch confirmed ones (posts, follower counts), Meta ads (daily)."""
    from ingest import social
    s = _session()
    if a.discover:
        print("candidates", social.discover(s))
        s.commit()
    print("fetched", social.fetch_all(s))
    s.commit()
    for cc in (a.ads or "").split(","):
        if cc:
            print("meta ads", cc, social.fetch_meta_ads(s, country=cc))
            s.commit()


def cmd_gr_declarations(a):
    from ingest import hellenic_parliament
    s = _session()
    r = hellenic_parliament.load_declarations(s, years={int(y) for y in a.years.split(",")} if a.years else None, limit=a.limit)
    s.commit()
    print({k: (len(v) if isinstance(v, list) else v) for k, v in r.items()})


def cmd_place_sync(a):
    """Phase 5 inputs: Kohesio projects, EFFIS burnt areas, NUTS regions, NYC permits/footprints, EGMS (local files)."""
    import logging
    from datetime import date
    s = _session()
    log = logging.getLogger("place-sync")
    want = set((a.only or "kohesio,effis,nuts,nyc,egms").split(","))
    steps = []
    if "kohesio" in want:
        from ingest import kohesio
        steps += [(f"kohesio:{cc}", lambda cc=cc: kohesio.load(s, cc)) for cc in a.countries.split(",")]
    if "effis" in want:
        from ingest import effis
        steps += [(f"effis:{y}", lambda y=y: effis.load_year(s, y)) for y in range(date.today().year - 1, date.today().year + 1)]
    if "nuts" in want:
        from engines.sat import regions
        steps.append(("nuts", lambda: str(regions.fetch(2))))
    if "nyc" in want:
        from ingest import permits
        steps.append(("nyc-permits", lambda: permits.load_nyc(s, since_year=date.today().year - 8, footprints_from=date.today().year - 4)))
    if "egms" in want:
        from ingest import egms
        steps.append(("egms", lambda: egms.load_dir(s)))
    for name, fn in steps:
        try:
            print(name, fn())
            s.commit()
        except Exception as e:  # noqa: BLE001
            s.rollback()
            log.warning("%s failed: %s", name, e)
            print(name, "FAILED", type(e).__name__, str(e)[:200])


def cmd_sat_run(a):
    """Satellite jobs with a budget: Plot Watch (every active plot), Ghost Projects, Burn-to-Build."""
    import warnings
    warnings.filterwarnings("ignore")
    from core.models import PlotWatch
    from engines.sat import burnbuild, ghost, plotwatch
    s = _session()
    for p in s.query(PlotWatch).filter_by(active=True):
        try:
            new = plotwatch.check(s, p)
            s.commit()
            print("plot", p.id, "alerts", len(new))
        except Exception as e:  # noqa: BLE001
            s.rollback()
            print("plot", p.id, "error", str(e)[:200])
    if not a.plots_only:
        print("ghost", ghost.run(s, limit=a.ghost_limit))
        s.commit()
        print("burn-build", burnbuild.run(s, limit=a.burn_limit))
        s.commit()


def cmd_plot_backtest(a):
    import json
    import warnings
    from datetime import date
    warnings.filterwarnings("ignore")
    from engines.sat import plotwatch
    ev = json.load(open(a.file))
    for e in ev:
        e["date"] = date.fromisoformat(e["date"])
    res = plotwatch.backtest(_session(), ev, passes=a.passes)
    for r in res:
        print(json.dumps(r, ensure_ascii=False))
    print("detected", sum(r["detected"] for r in res), "/", len(res))


def cmd_s01_area(a):
    """S01 on one area of an open parcel map: load parcels, build the seasonal NDVI profile, WorldCover for low ones."""
    import warnings
    warnings.filterwarnings("ignore")
    from core.models import Parcel
    from engines.sat import landuse
    from ingest import parcels
    s = _session()
    bbox = tuple(float(x) for x in a.bbox.split(","))
    print(parcels.load_nl(s, bbox, year=a.year))
    ps = [p for p in s.query(Parcel).filter(Parcel.source == "pdok_brp", Parcel.year == a.year, Parcel.use_class == "permanent_grassland")
          if bbox[0] <= p.lon <= bbox[2] and bbox[1] <= p.lat <= bbox[3]]
    print("seasons", landuse.profile_area(s, ps, a.year))
    for p in ps:
        vals = [v for v in (p.sat or {}).get("ndvi_by_season") or [] if v is not None]
        if len(vals) >= 3 and max(vals) < 0.2:
            p.sat = {**p.sat, "worldcover": landuse.worldcover_class(p)}
    s.commit()


def cmd_insideairbnb(a):
    """Inside Airbnb city file (CC BY 4.0) -> data/insideairbnb/<city>.json of [lat, lon, price] for Rental Check."""
    import csv
    import gzip
    import io
    import json
    from pathlib import Path
    from core import config as cfg
    from ingest.http import client, get
    with client(timeout=300) as c:
        raw = get(c, a.url, max_bytes=300_000_000).content
    rows = csv.DictReader(io.StringIO(gzip.decompress(raw).decode("utf-8", "replace") if a.url.endswith(".gz") else raw.decode()))
    pts = []
    for r in rows:
        try:
            pts.append([float(r["latitude"]), float(r["longitude"]), float((r.get("price") or "").replace("$", "").replace(",", "") or 0)])
        except (KeyError, ValueError):
            continue
    p = Path(cfg.DATA_DIR) / "insideairbnb" / f"{a.city.lower()}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(pts))
    print(p, len(pts))


def cmd_cams_sync(a):
    """Cam Monitor: pull every official source catalogue, then run a liveness pass."""
    from engines import cams
    from ingest import cams as icams
    s = _session()
    print(icams.sync(s, only=set(a.only.split(",")) if a.only else None))
    for _ in range(a.rounds):
        r = cams.liveness(s, limit=a.batch, per_source=a.per_source, workers=24, older_than_h=a.older_than_h)
        s.commit()
        print("liveness", r)
        if not r:
            break


def cmd_watch_sync(a):
    """Disruptions feeds, gov/mil aircraft, satellite orbits and narrative trends."""
    import logging
    from engines import assets, narrative, space
    from ingest import disruptions
    s = _session()
    log = logging.getLogger("watch-sync")
    print("disruptions", disruptions.sync(s, only=set(a.only.split(",")) if a.only else None))
    for name, fn in (("planes-db", assets.refresh_planes), ("aircraft", lambda: assets.aircraft(s)), ("tle", space.refresh)):
        try:
            print(name, fn())
            s.commit()
        except Exception as e:  # noqa: BLE001
            s.rollback()
            log.warning("%s failed: %s", name, e)
    if a.narrative:
        for t in narrative.topics():
            try:
                print("gdelt", t, narrative.gdelt(s, t), narrative.social_totals(s, t))
                s.commit()
            except Exception as e:  # noqa: BLE001
                s.rollback()
                log.warning("narrative %s failed: %s", t, e)


def cmd_vision_run(a):
    """E5 events-only analysis on cameras marked vision=true (set with --pick N to choose busy city cameras)."""
    from core.models import Camera
    from engines import vision
    s = _session()
    if a.pick:
        for c in s.query(Camera).filter(Camera.source.in_(("nyc", "tfl")), Camera.status == "live", Camera.kind == "image").limit(a.pick):
            c.vision = True
        s.commit()
    print(vision.run(s, limit=a.limit))
    s.commit()


def cmd_geotruth_bench(a):
    import warnings
    warnings.filterwarnings("ignore")
    from engines.geotruth import benchmark
    res = benchmark.run()
    for r in res:
        print(r["id"], r["truth"], r["verdict"], r["score"], "OK" if r["correct"] else "WRONG")
    print("correct", sum(r["correct"] for r in res), "/", len(res))


# ---------------------------------------------------------------- Phase 7: advanced and watchdog modules
def _after(s, record_types):
    from core.pipeline import on_new_records
    r = on_new_records(s, record_types)
    s.commit()
    print("detectors", r["detectors"], "tier changes", len(r["tier_changes"]))


def cmd_fairprice_sync(a):
    """M3: priced award notices from TED, normalisation, out-of-fold quantile models, flags F01-F03."""
    import json
    from engines import fairprice
    s = _session()
    cats = a.cats.split(",") if a.cats else list(fairprice.CATS)
    y0, y1 = (int(x) for x in a.years.split("-"))
    for c in cats:
        print(c, fairprice.fetch(s, c, range(y0, y1 + 1)))
    print("normalised", fairprice.normalise(s))
    for c in cats:
        print(json.dumps(fairprice.fit(s, c)))
    s.commit()
    _after(s, ["price_obs"])


def cmd_fairprice_backtest(a):
    import json
    from engines import fairprice
    s = _session()
    print(json.dumps({c: {"fit": None, "backtest": fairprice.backtest(s, c)} for c in fairprice.CATS}, indent=1))


def cmd_report_add(a):
    """M2: add a paid study/report (public URL or local file) with its contract details, then check it."""
    from pathlib import Path
    from engines import copypaste
    s = _session()
    data = Path(a.file).read_bytes() if a.file else None
    rep = copypaste.add_report(s, data=data, url=a.url, title=a.title, buyer_name=a.buyer, supplier_name=a.supplier,
                               value_eur=a.value, cpv=a.cpv, year=a.year, contract_id=a.contract_id)
    copypaste.analyse(s, rep)
    s.commit()
    print(rep.id, rep.pages, "pages", f"copied {rep.copied_share:.1%}" if rep.copied_share is not None else "", rep.eur_per_original_page)
    _after(s, ["consult_report"])


def cmd_copypaste_run(a):
    from core.models import ConsultReport
    from engines import copypaste
    s = _session()
    q = s.query(ConsultReport)
    if not a.all:
        q = q.filter(ConsultReport.checked_at.is_(None))
    for r in q:
        copypaste.analyse(s, r)
        s.commit()
        print(r.id, r.copied_share)
    _after(s, ["consult_report"])


def cmd_promises_sync(a):
    """M6: statements → promises → links to tenders/contracts → status → re-announcements → flags R01-R03."""
    from datetime import datetime
    from core.models import Promise
    from engines import promises
    s = _session()
    if not a.link_only:
        print(promises.govuk(s, since=a.since, until=a.until, per_topic=a.per_topic))
    n = 0
    q = s.query(Promise) if a.relink else s.query(Promise).filter(Promise.checked_at.is_(None))
    for p in q:
        try:
            p.links = promises.link_uk(s, p) if p.country == "GB" else promises.link_eu(s, p)
            p.checked_at = datetime.utcnow()
        except Exception as e:  # noqa: BLE001
            print("link failed", p.id, e)
        n += 1
    for p in s.query(Promise):
        promises.update_status(p)
    print("linked", n, "re-announced groups", promises.cluster_reannouncements(s))
    s.commit()
    _after(s, ["promise"])


def cmd_mirrorgap_sync(a):
    from engines import mirrorgap
    s = _session()
    print("chp", mirrorgap.sync_chp(s))
    if not a.chp_only:
        print("mirror", mirrorgap.sync_mirror(s, years=tuple(int(y) for y in a.years.split(","))))
    s.commit()
    _after(s, ["trade_flow"])


def cmd_elections_load(a):
    """W5: load official polling-station results. --format ru-cec | csv (with --map JSON: region, station, registered,
    cast, valid, parties[])."""
    import csv
    import json
    from engines import elections
    s = _session()
    if a.format == "ru-cec":
        n = elections.load_ru_cec(s, a.election, a.file)
    else:
        with open(a.file, newline="", encoding="utf-8-sig") as f:
            n = elections.load_csv(s, a.election, csv.DictReader(f), json.loads(a.map), source=a.source)
    s.commit()
    print(n, "stations")


def cmd_elections_run(a):
    from engines import elections
    s = _session()
    r = elections.run(s, a.election, previous=a.previous, sims=a.sims)
    print(a.election, r["stations"], "stations,", len(r["regions"]), "regions")
    _after(s, ["election_station"])


def cmd_profitshift_load(a):
    import csv
    from engines import profitshift
    s = _session()
    if a.euto:
        print(profitshift.load_banks_euto(s, a.euto))
    if a.csv:
        with open(a.csv, newline="", encoding="utf-8-sig") as f:
            print(profitshift.load_csv(s, csv.DictReader(f), source=a.source or a.csv))
    s.commit()
    _after(s, ["cbcr_row"])


def cmd_property_sync(a):
    """W6: OCOD files you downloaded into data/property/ (full + change files), Price Paid data, ROE owners, screening."""
    from core.models import PropertyTitle
    from engines import property as prop
    s = _session()
    for f in prop.files():
        if f.name.lower().startswith("pp-"):
            print(f.name, prop.load_price_paid(s, f))
        else:
            print(f.name, prop.load_ocod(s, f, change="cou" in f.name.lower() or "change" in f.name.lower()))
        s.commit()
    for pt in s.query(PropertyTitle).filter(PropertyTitle.removed.is_(None)):
        if pt.beneficial_owners is None:
            bo = prop.beneficial_owners(s, pt)
            if bo is not None:
                pt.beneficial_owners = bo
        pt.screen = prop.screen(s, pt)
    s.commit()
    _after(s, ["property_title"])


def cmd_plumes_sync(a):
    from engines import plumes
    s = _session()
    if a.sbti:
        print("sbti", plumes.load_sbti(s, a.sbti))
    print("plumes", plumes.sync_plumes(s))
    print("sources", plumes.cluster_sources(s))
    s.commit()
    print("operators", plumes.operators(s))
    _after(s, ["plume", "climate_claim", "emission_record"])


def cmd_doubledip_sync(a):
    from engines import doubledip
    s = _session()
    for c in a.countries.split(","):
        print(c, "iati", doubledip.sync_iati(s, c), "worldbank", doubledip.sync_worldbank(s, c))
    s.commit()
    _after(s, ["aid_project"])


def cmd_risk_run(a):
    from engines import risk
    s = _session()
    print(risk.run(s, geocode_places=not a.no_geocode))
    s.commit()


def cmd_citizen_tasks(a):
    from engines import citizen
    s = _session()
    print("new tasks", citizen.create_tasks(s))
    s.commit()


# ---------------------------------------------------------------- Phase 8: OSINT toolkit, front door, public site
def cmd_infra_crawl(a):
    """O1: snapshot domains (a file of domains, outlet websites, and every domain already in the crawl), then clusters."""
    from pathlib import Path
    from core.models import InfraSnapshot
    from engines import infra, media
    s = _session()
    ds = set()
    if a.file:
        ds |= {infra.norm_domain(x) for x in Path(a.file).read_text().split() if "." in x}
    if a.media:
        ds |= {infra.norm_domain(o["website"]) for o in media.outlets(s) if o.get("website")}
    if a.refresh:
        ds |= {d for (d,) in s.query(InfraSnapshot.domain).distinct()}
    n, bad = infra.crawl(s, sorted(ds), source=a.source)
    for d, err in bad:
        print("failed", d, err)
    cl = infra.clusters(s)
    print("snapshots", n, "networks", len(cl), "largest", cl[0]["size"] if cl else 0)


def cmd_media_sync(a):
    from engines import media
    s = _session()
    for c in a.countries.split(","):
        print(c, media.sync_wikidata(s, c))
    s.commit()


def cmd_gazette_sync(a):
    from core.models import Entity, GazetteNotice, Watchlist
    from engines import gazette
    s = _session()
    before = {i for (i,) in s.query(GazetteNotice.id)}
    print("gazette", gazette.sync_gazette(s, pages=a.pages))
    names = [e.canonical_name for e in s.query(Entity).filter(Entity.id.in_([int(w.value) for w in s.query(Watchlist).filter(Watchlist.kind.in_(("entity", "company"))) if str(w.value).isdigit()]))]
    print("courtlistener", gazette.courtlistener(s, names))
    new = s.query(GazetteNotice).filter(~GazetteNotice.id.in_(before)).all() if before else s.query(GazetteNotice).all()
    print("matched", gazette.match(s, new), "alerts", gazette.alerts(s, [g for g in new if g.entity_ids]))
    s.commit()


def cmd_crypto_sync(a):
    from engines import crypto
    s = _session()
    print("ofac", crypto.sync_ofac(s))
    s.commit()
    print("watched checked", crypto.check_watched(s))
    s.commit()
    _after(s, ["crypto_address"])


def cmd_crypto_watch(a):
    from engines import crypto
    s = _session()
    r = crypto.add_watched(s, a.address, a.label, a.source_url, a.entity_id)
    s.commit()
    print("watching", r.address)


def cmd_serve(a):
    import uvicorn
    # access_log off: Shield tools must not log which links/texts people check
    uvicorn.run("web.app:app", host=a.host, port=a.port, proxy_headers=True, forwarded_allow_ips="127.0.0.1",
                access_log=False)


def main(argv=None):
    p = argparse.ArgumentParser(prog="suite")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate").set_defaults(f=cmd_migrate)
    sub.add_parser("init-db").set_defaults(f=cmd_init_db)
    r = sub.add_parser("reviewer-add"); r.add_argument("name"); r.add_argument("--role", default="reviewer")
    r.set_defaults(f=cmd_reviewer_add)
    r = sub.add_parser("reviewer-reset"); r.add_argument("name"); r.set_defaults(f=cmd_reviewer_reset)
    sub.add_parser("health-check").set_defaults(f=cmd_health_check)
    r = sub.add_parser("daily-summary"); r.add_argument("--dry", action="store_true"); r.set_defaults(f=cmd_daily_summary)
    sub.add_parser("alert-test").set_defaults(f=cmd_alert_test)
    sub.add_parser("resolve").set_defaults(f=cmd_resolve)
    r = sub.add_parser("run-detectors"); r.add_argument("ids", nargs="?"); r.set_defaults(f=cmd_run_detectors)
    r = sub.add_parser("rescore"); r.add_argument("--quiet", action="store_true"); r.set_defaults(f=cmd_rescore)
    sub.add_parser("synth").set_defaults(f=cmd_synth)
    r = sub.add_parser("worker"); r.add_argument("queues", nargs="?"); r.set_defaults(f=cmd_worker)
    r = sub.add_parser("lists-refresh"); r.add_argument("--tranco", action="store_true"); r.set_defaults(f=cmd_lists_refresh)
    r = sub.add_parser("company-sync"); r.add_argument("--since"); r.add_argument("--max-pages", type=int)
    r.set_defaults(f=cmd_company_sync)
    sub.add_parser("icij-load").set_defaults(f=cmd_icij_load)
    sub.add_parser("sanctions-load").set_defaults(f=cmd_sanctions_load)
    r = sub.add_parser("diavgeia-sync"); r.add_argument("--hours", type=int, default=2); r.set_defaults(f=cmd_diavgeia_sync)
    r = sub.add_parser("diavgeia-backfill"); r.add_argument("--from", dest="start", default="2021-01-01")
    r.add_argument("--to", dest="end"); r.add_argument("--types"); r.set_defaults(f=cmd_diavgeia_backfill)
    r = sub.add_parser("ted-sync"); r.add_argument("--days", type=int, default=3); r.add_argument("--from", dest="start")
    r.add_argument("--to", dest="end"); r.set_defaults(f=cmd_ted_sync)
    r = sub.add_parser("m4-recheck"); r.add_argument("--limit", type=int, default=3000); r.set_defaults(f=cmd_m4_recheck)
    r = sub.add_parser("docs-xray"); r.add_argument("--limit", type=int, default=200); r.set_defaults(f=cmd_docs_xray)
    r = sub.add_parser("integrity-run"); r.add_argument("--quiet", action="store_true"); r.set_defaults(f=cmd_integrity_run)
    r = sub.add_parser("backtest-org"); r.add_argument("--org", required=True); r.add_argument("--from", dest="start", default="2019-01-01")
    r.add_argument("--to", dest="end", default="2025-12-31"); r.add_argument("--known"); r.set_defaults(f=cmd_backtest_org)
    r = sub.add_parser("review-batch"); r.add_argument("--n", type=int, default=20); r.set_defaults(f=cmd_review_batch)
    sub.add_parser("moneyfinder-check").set_defaults(f=cmd_moneyfinder_check)
    r = sub.add_parser("power-sync"); r.add_argument("--only"); r.add_argument("--since", type=int, default=2019)
    r.add_argument("--ptr-limit", type=int, default=150); r.add_argument("--htv-pages", type=int, default=20); r.add_argument("--all-tr", action="store_true"); r.set_defaults(f=cmd_power_sync)
    r = sub.add_parser("lobby-sync"); r.add_argument("--initiatives"); r.add_argument("--publications"); r.add_argument("--ref")
    r.add_argument("--ep-docs"); r.add_argument("--no-attachments", action="store_true"); r.set_defaults(f=cmd_lobby_sync)
    r = sub.add_parser("social-sync"); r.add_argument("--discover", action="store_true"); r.add_argument("--ads", default="GR,CY")
    r.set_defaults(f=cmd_social_sync)
    r = sub.add_parser("gr-declarations"); r.add_argument("--years"); r.add_argument("--limit", type=int); r.set_defaults(f=cmd_gr_declarations)
    r = sub.add_parser("place-sync"); r.add_argument("--only"); r.add_argument("--countries", default="GR,CY"); r.set_defaults(f=cmd_place_sync)
    r = sub.add_parser("sat-run"); r.add_argument("--plots-only", action="store_true"); r.add_argument("--ghost-limit", type=int, default=40)
    r.add_argument("--burn-limit", type=int, default=10); r.set_defaults(f=cmd_sat_run)
    r = sub.add_parser("plot-backtest"); r.add_argument("--file", default="engines/sat/data/known_changes.json"); r.add_argument("--passes", type=int, default=2)
    r.set_defaults(f=cmd_plot_backtest)
    r = sub.add_parser("s01-area"); r.add_argument("--bbox", required=True, help="minlon,minlat,maxlon,maxlat"); r.add_argument("--year", type=int, required=True)
    r.set_defaults(f=cmd_s01_area)
    r = sub.add_parser("insideairbnb"); r.add_argument("--city", required=True); r.add_argument("--url", required=True); r.set_defaults(f=cmd_insideairbnb)
    r = sub.add_parser("cams-sync"); r.add_argument("--only"); r.add_argument("--rounds", type=int, default=40)
    r.add_argument("--batch", type=int, default=600); r.add_argument("--per-source", type=int, default=4); r.add_argument("--older-than-h", type=int, default=6)
    r.set_defaults(f=cmd_cams_sync)
    r = sub.add_parser("watch-sync"); r.add_argument("--only"); r.add_argument("--narrative", action="store_true"); r.set_defaults(f=cmd_watch_sync)
    r = sub.add_parser("vision-run"); r.add_argument("--pick", type=int, default=0); r.add_argument("--limit", type=int, default=200)
    r.set_defaults(f=cmd_vision_run)
    sub.add_parser("geotruth-bench").set_defaults(f=cmd_geotruth_bench)
    r = sub.add_parser("fairprice-sync"); r.add_argument("--cats"); r.add_argument("--years", default="2023-2026"); r.set_defaults(f=cmd_fairprice_sync)
    sub.add_parser("fairprice-backtest").set_defaults(f=cmd_fairprice_backtest)
    r = sub.add_parser("report-add"); r.add_argument("--url"); r.add_argument("--file"); r.add_argument("--title"); r.add_argument("--buyer")
    r.add_argument("--supplier"); r.add_argument("--value", type=float); r.add_argument("--cpv"); r.add_argument("--year", type=int)
    r.add_argument("--contract-id", type=int); r.set_defaults(f=cmd_report_add)
    r = sub.add_parser("copypaste-run"); r.add_argument("--all", action="store_true"); r.set_defaults(f=cmd_copypaste_run)
    r = sub.add_parser("promises-sync"); r.add_argument("--since", default="2019-01-01"); r.add_argument("--until"); r.add_argument("--per-topic", type=int, default=100)
    r.add_argument("--link-only", action="store_true"); r.add_argument("--relink", action="store_true"); r.set_defaults(f=cmd_promises_sync)
    r = sub.add_parser("mirrorgap-sync"); r.add_argument("--chp-only", action="store_true"); r.add_argument("--years", default="2023,2024"); r.set_defaults(f=cmd_mirrorgap_sync)
    r = sub.add_parser("elections-load"); r.add_argument("--election", required=True); r.add_argument("--file", required=True)
    r.add_argument("--format", default="csv", choices=["csv", "ru-cec"]); r.add_argument("--map"); r.add_argument("--source"); r.set_defaults(f=cmd_elections_load)
    r = sub.add_parser("elections-run"); r.add_argument("--election", required=True); r.add_argument("--previous"); r.add_argument("--sims", type=int, default=60)
    r.set_defaults(f=cmd_elections_run)
    r = sub.add_parser("profitshift-load"); r.add_argument("--euto"); r.add_argument("--csv"); r.add_argument("--source"); r.set_defaults(f=cmd_profitshift_load)
    sub.add_parser("property-sync").set_defaults(f=cmd_property_sync)
    r = sub.add_parser("plumes-sync"); r.add_argument("--sbti"); r.set_defaults(f=cmd_plumes_sync)
    r = sub.add_parser("doubledip-sync"); r.add_argument("--countries", default="MD"); r.set_defaults(f=cmd_doubledip_sync)
    r = sub.add_parser("risk-run"); r.add_argument("--no-geocode", action="store_true"); r.set_defaults(f=cmd_risk_run)
    sub.add_parser("citizen-tasks").set_defaults(f=cmd_citizen_tasks)
    r = sub.add_parser("infra-crawl"); r.add_argument("--file"); r.add_argument("--media", action="store_true"); r.add_argument("--refresh", action="store_true")
    r.add_argument("--source", default="investigation"); r.set_defaults(f=cmd_infra_crawl)
    r = sub.add_parser("media-sync"); r.add_argument("--countries", default="GR,CY"); r.set_defaults(f=cmd_media_sync)
    r = sub.add_parser("gazette-sync"); r.add_argument("--pages", type=int, default=10); r.set_defaults(f=cmd_gazette_sync)
    sub.add_parser("crypto-sync").set_defaults(f=cmd_crypto_sync)
    r = sub.add_parser("crypto-watch"); r.add_argument("address"); r.add_argument("--label", required=True); r.add_argument("--source-url", required=True)
    r.add_argument("--entity-id", type=int); r.set_defaults(f=cmd_crypto_watch)
    r = sub.add_parser("person-audit"); r.add_argument("--n", type=int, default=200); r.set_defaults(f=cmd_person_audit)
    r = sub.add_parser("power-pages"); r.add_argument("--n", type=int, default=10); r.set_defaults(f=cmd_power_pages)
    r = sub.add_parser("serve"); r.add_argument("--host", default="127.0.0.1"); r.add_argument("--port", type=int, default=8090)
    r.set_defaults(f=cmd_serve)
    a = p.parse_args(argv)
    config.ensure_dirs()
    a.f(a)


if __name__ == "__main__":
    main()
