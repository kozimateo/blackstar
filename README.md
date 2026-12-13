<p align="center"><img src="docs/media/intro.gif" alt="Black Star intro: a star falls, hits, and becomes the logo" width="800"></p>

<h1 align="center">Black Star</h1>
<p align="center"><b>Free tools that check public money, public power and the messages people send you.</b><br>
31 tools · official public data only · nothing you check is stored<br>
<a href="https://opblackstar.xyz"><b>opblackstar.xyz</b></a></p>

## What it does

- **Everyday checks**: Link Check, Scam Radar, Real Company, Money Finder, Privacy Check, Rental Check
- **Watchdog**: Fair Price, Copy-Paste, Promises, Mirror Gap, Elections, Profit Shift, Double Dip, Courts
- **Investigations (OSINT)**: one search box for companies, websites, coordinates, ships and wallets, with Infra X-ray, Media, Crypto Trail and Image Lab
- **Watch and space**: official traffic cameras, Geo-Truth, satellite Plot Watch, Sky Sweep, and live in-browser camera tools (Street HUD, Road Radar)

Every tool opens with its own interactive 3D view: drag to turn, click to switch.

<p align="center"><img src="docs/media/home.jpg" alt="Black Star home page" width="900"></p>

## The tools

<table>
<tr><td width="50%"><img src="docs/media/image-lab.jpg" alt="Image Lab"><br><b>Image Lab</b>: a photo as a 3D particle relief with error levels</td><td width="50%"><img src="docs/media/link-check.jpg" alt="Link Check"><br><b>Link Check</b>: a link traced part by part</td></tr>
<tr><td width="50%"><img src="docs/media/scam-radar.jpg" alt="Scam Radar"><br><b>Scam Radar</b>: an example scam text breaking apart</td><td width="50%"><img src="docs/media/crypto.jpg" alt="Crypto Trail"><br><b>Crypto Trail</b>: wallet hops on the public ledger</td></tr>
<tr><td width="50%"><img src="docs/media/company.jpg" alt="Real Company"><br><b>Real Company</b>: what the public registers say</td><td width="50%"><img src="docs/media/infra.jpg" alt="Infra X-ray"><br><b>Infra X-ray</b>: shared IDs and servers between sites</td></tr>
<tr><td width="50%"><img src="docs/media/media.jpg" alt="Media"><br><b>Media</b>: who owns what, and the public money around it</td><td width="50%"><img src="docs/media/money-finder.jpg" alt="Money Finder"><br><b>Money Finder</b>: one search, every official state site</td></tr>
<tr><td width="50%"><img src="docs/media/place.jpg" alt="Place"><br><b>Place</b>: real USGS LiDAR laser scan, drone path</td><td width="50%"><img src="docs/media/rental-check.jpg" alt="Rental Check"><br><b>Rental Check</b>: false-colour scan of a listed house</td></tr>
<tr><td width="50%"><img src="docs/media/geo-truth.jpg" alt="Geo-Truth"><br><b>Geo-Truth</b>: sun, shadow and skyline against a claimed time</td><td width="50%"><img src="docs/media/sky-sweep.jpg" alt="Sky Sweep"><br><b>Sky Sweep</b>: planet transits and live light curves</td></tr>
<tr><td width="50%"><img src="docs/media/watch.jpg" alt="Watch"><br><b>Watch</b>: 4K Earth with live layers</td><td width="50%"><img src="docs/media/fair-price.jpg" alt="Fair Price"><br><b>Fair Price</b>: one contract against 412 like it</td></tr>
<tr><td width="50%"><img src="docs/media/promises.jpg" alt="Promises"><br><b>Promises</b>: a promised bridge, built only as far as the money</td><td width="50%"><img src="docs/media/privacy-check.jpg" alt="Privacy Check"><br><b>Privacy Check</b>: what can see your location, switched off one by one</td></tr>
</table>

<p align="center"><img src="docs/media/hub-tool.jpg" alt="Tool switcher" width="900"><br><i>The tool switcher: a wheel of every tool, with a terminal, status bar and live preview</i></p>

## Rules the tools follow

- Public, official data only. No scraping behind logins or captchas, and no private or unsecured cameras.
- No tracking of private people: no face recognition, no plate reading, no lookups of emails, phones or usernames.
- Every flag shows its sources and the innocent explanations. A flag is a lead, not an accusation.
- Named people stay hidden until a legal review. The tools never store what visitors check.

Credits: 3D scans from USGS 3DEP LiDAR (public domain), space imagery from Solar System Scope (CC BY 4.0, NASA data), Image Lab photo from NASA (public domain), tool switcher based on dev-portfolio-template by Pavan Joshi (MIT). Full list: `docs/LICENCES.md`. Licence: AGPL-3.0.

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
