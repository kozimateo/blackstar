# Suite

One monorepo for the tool suite: Shield (Link Check, Scam Radar, Money Finder, Privacy Check), Integrity,
Watch, Property and OSINT, on a shared core. Build order and status: `PROGRESS.md`.

## Run locally
```
pip install -r requirements-dev.txt
python -m pytest -q                # SQLite, no network
python -m cli init-db && python -m cli synth   # demo data with planted patterns
python -m cli reviewer-add me      # prints a login token once
python -m cli serve                # http://127.0.0.1:8090/ (front door), /health, /review
```

## Deploy (Oracle VM, Ubuntu)
From Oracle Cloud Shell: copy `suite.zip` to the VM, unzip, then `sudo bash deploy/install-base.sh`.
Edit `/opt/suite/.env` yourself (DOMAIN, optional keys) and run the installer again. It is idempotent.
Keys are optional: a module whose key is missing skips that source and logs it.

After the base installer, each later phase has its own: `deploy/install-watch.sh` (Phase 6),
`deploy/install-watchdog.sh` (Phase 7), `deploy/install-osint.sh` (Phase 8).

## Module guides
Commands, timers, keys, rules and data licences per phase: `docs/modules/watch.md` (Cam Monitor, Disruptions, E5,
Geo-Truth, Asset Tracker, Narrative Radar), `docs/modules/watchdog.md` (Fair Price, Copy-Paste, Promises, Mirror Gap,
Elections, Profit Shift, Property, Plumes, Double Dip, Risk, Citizen Check), `docs/modules/osint.md` (front door,
search + graph, Infra X-ray, Media, Courts, Crypto, Image Lab, Place Time Machine, public site, journalist leads).
Validation reports and screenshots: `docs/reports/`.

## Layout
`core/` db, migrations, entity resolution, graph, scoring, cases, alerts, archive, SSRF-safe fetch ·
`detectors/` one file per detector · `engines/` · `products/` · `ingest/<source>/` · `web/` · `deploy/` · `tests/` · `docs/`

## Rules built in
Public official data only · no tracking of private people · person cases need two reviewers to publish ·
every flag links to an archived source document · user-supplied URLs go through `core/netsafe.py` (SSRF blocks,
size caps, timeouts, no scripts) · user content is never stored by Shield tools.
