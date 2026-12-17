<p align="center"><img src="docs/media/start-page.webp" width="100%" alt="Black Star start page with the animated star, catalogue charts and Halo"></p>

<p align="center"><a href="https://opblackstar.xyz">Open Black Star ↗</a> · <a href="#individual-projects">Individual projects</a> · <a href="#methodology-and-safeguards">Methods</a> · <a href="#run-locally">Self-host</a></p>

Press **Ctrl K** or select **Halo** to find a tool. Drag Halo to move it. Choose **Sky Dive** to explore by subject. Optional voice commands use your browser’s speech service, which may process audio online.

Follow a contract from award to delivery, trace who owns a company, or check a suspicious message. Black Star brings the records, comparisons and source links together so you can verify each finding.

## Who it is for

| | |
|---|---|
| **Journalists and newsrooms** | Check procurement, ownership and spending stories against primary sources before publication. |
| **Private investigators and due-diligence analysts** | Verify companies, assets and transactions through official registers, filings and public ledgers. |
| **Researchers, NGOs and watchdogs** | Monitor public contracts, development promises and campaign finance at scale. |
| **Citizens** | See where public money goes and hold elected officials to what they promised. |

## What it helps you do

- **Follow public money**: benchmark contract prices, detect single-bid awards, spot the same project funded twice, and track promised works on the ground.
- **Scrutinise those in power**: compare officials' public declarations, lobbying records and political finance with the contracts and companies around them.
- **Expose hidden networks**: link companies, websites, media outlets and wallets that share owners, infrastructure or funding.
- **Verify evidence**: test whether a photo was edited, when and where it was taken, and whether a document copies an earlier source.
- **Detect fraud and scams**: screen companies, links, messages and crypto addresses against official registers, sanctions lists and threat data.

## Individual projects

These public repositories contain artwork and project descriptions. The investigation tools currently run from this repository.

| Everyday checks | More checks | Interactive studies |
| --- | --- | --- |
| [Link Check](https://github.com/kozimateo/blackstar-link-check) | [Privacy Check](https://github.com/kozimateo/blackstar-privacy-check) | [Bar](https://github.com/kozimateo/blackstar-bar) |
| [Scam Radar](https://github.com/kozimateo/blackstar-scam-radar) | [Rental Check](https://github.com/kozimateo/blackstar-rental-check) | [Frame Diff](https://github.com/kozimateo/blackstar-frame-diff) |
| [Real Company](https://github.com/kozimateo/blackstar-company) | [Plot Watch](https://github.com/kozimateo/blackstar-plot-watch) | [Review](https://github.com/kozimateo/blackstar-review) |
| [Money Finder](https://github.com/kozimateo/blackstar-money-finder) |  |  |

## Methodology and safeguards

Black Star is built so that its findings can be checked, cited and defended.

1. **Official public sources only.** Government registers, procurement portals, official gazettes, court records, sanctions lists, public ledgers and public-domain imagery. No scraping behind logins or captchas, and no leaked or breached data.
2. **Every flag shows its evidence.** Each result links to its sources, shows how it was calculated, and lists the innocent explanations that could account for it.
3. **A flag is a lead, not an accusation.** Outliers and patterns are starting points for reporting, never conclusions. Confirm with documents and right of reply before publishing.
4. **Focus on public power, not private lives.** The tools examine public officials, public money and organisations. They do not profile private individuals: no face recognition, no licence-plate reading, no lookups of personal emails, phone numbers, usernames or home addresses.
5. **Legal review before naming people.** Findings that name individuals stay hidden from the public site until they pass legal review.
6. **Privacy for users.** Searches are not stored or logged, no account is needed, and the code is open for anyone to audit.

## Data and credits

USGS 3DEP LiDAR (public domain) · NASA imagery (public domain) · Solar System Scope textures (CC BY 4.0, NASA data) · onnxruntime-web (MIT) · three.js (MIT) · YOLO11n (AGPL-3.0) · tool switcher based on dev-portfolio-template by Pavan Joshi (MIT). Full list and licences: `docs/LICENCES.md`.

## Contributing

Issues and pull requests are welcome, especially new official data sources, country coverage, translations and methodology reviews. Report security issues privately through GitHub's security advisories rather than public issues.

## Licence

AGPL-3.0. If you run a modified version as a public service, you must publish your changes.

---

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

Watch uses [Natural Earth](https://www.naturalearthdata.com/) public-domain land outlines for its overview illustration.
