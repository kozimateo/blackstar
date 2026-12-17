[![Black Star — 31 tools for investigating public records](docs/media/windows-preview.svg)](https://opblackstar.xyz/)

**[Download for Windows ↗](https://github.com/kozimateo/blackstar/releases/download/windows-preview-2/BlackStar-Windows-x64.zip)** · [Release notes and checksum](https://github.com/kozimateo/blackstar/releases/tag/windows-preview-2) · [Request software or get email updates](https://opblackstar.xyz/) · [Self-host](#run-locally)

Use Black Star to follow a public contract, trace company ownership, or check a suspicious message. The Windows app brings 31 tools together with their source links and comparisons.

## Start on Windows

1. Download the **264 MB ZIP** for Windows 10 or 11 x64. This preview is unsigned. Compare the ZIP’s SHA-256 hash with [SHA256SUMS.txt](https://github.com/kozimateo/blackstar/releases/download/windows-preview-2/SHA256SUMS.txt).
2. Extract the entire folder and open **BlackStar.exe**. Keep the runtime and application folders together. The app requires Microsoft Edge WebView2 and includes its own Python runtime.
3. Click **Halo** in the bottom right or press **Ctrl K** to find a tool. Drag Halo to reposition it. Select **Sky Dive** to browse by subject.

Live lookups need internet access. Some tools require separate datasets, configured services, or models. Voice commands depend on browser support and may use online speech processing.

<details>
<summary>Desktop preview</summary>

![Desktop dashboard with the interactive Black Star logo and tool catalogue](docs/media/start-page.webp)

</details>

## Source code

[Windows launcher](desktop/) · [Desktop interface](web/) · [Tools](products/) · [Landing page](website/index.js) · [Methods](#methodology-and-safeguards)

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

Each repository includes its own source, setup guide, running interface preview and browser test. Use Python 3.12 to run a single tool independently. The [Windows package](#start-on-windows) includes the complete suite.

| Project | What it does |
| --- | --- |
| [Link Check](https://github.com/kozimateo/blackstar-link-check) | Trace redirects and inspect domain signals. |
| [Scam Radar](https://github.com/kozimateo/blackstar-scam-radar) | Review suspicious messages for impersonation and payment requests. |
| [Privacy Check](https://github.com/kozimateo/blackstar-privacy-check) | Work through a device settings checklist. |
| [Real Company](https://github.com/kozimateo/blackstar-company) | Compare business identifiers and registry records. |
| [Rental Check](https://github.com/kozimateo/blackstar-rental-check) | Check a listing for suspicious domains and registration details. |
| [Plot Watch](https://github.com/kozimateo/blackstar-plot-watch) | Save a parcel and run satellite change checks. |
| [Money Finder](https://github.com/kozimateo/blackstar-money-finder) | Browse official US unclaimed property directories. |
| [Bar](https://github.com/kozimateo/blackstar-bar) | Position a floating control inside a viewport. |
| [Frame Diff](https://github.com/kozimateo/blackstar-frame-diff) | Measure pixel changes between grayscale frames. |
| [Review](https://github.com/kozimateo/blackstar-review) | Test approval and rejection of proposed actions. |

## Methodology and safeguards

Black Star is built so that its findings can be checked, cited and defended.

1. **Official public sources only.** Government registers, procurement portals, official gazettes, court records, sanctions lists, public ledgers and public-domain imagery. No scraping behind logins or captchas, and no leaked or breached data.
2. **Every flag shows its evidence.** Each result links to its sources, shows how it was calculated, and lists the innocent explanations that could account for it.
3. **A flag is a lead, not an accusation.** Outliers and patterns are starting points for reporting, never conclusions. Confirm with documents and right of reply before publishing.
4. **Focus on public power, not private lives.** The tools examine public officials, public money and organisations. They do not profile private individuals: no face recognition, no licence-plate reading, no lookups of personal emails, phone numbers, usernames or home addresses.
5. **Legal review before naming people.** Findings that name individuals stay hidden from the public site until they pass legal review.
6. **Email preferences.** Direct downloads require no account. The optional website form stores your email and choices separately from the desktop app. [Remove your email](https://opblackstar.xyz/blackstar-access/manage) at any time.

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
