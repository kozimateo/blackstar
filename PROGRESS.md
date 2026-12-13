# PROGRESS

_Last update: 2026-12-12 (Phase 8 — all phases built)_

| Phase | Status |
|---|---|
| 0 Foundations | **done** |
| 1 Shield quick wins (Link Check, Scam Radar, Money Finder, Privacy Check) | **done** |
| 2 Company engine + Real Company | **done** |
| 3 Integrity core (Diavgeia, TED, detectors, M4, O2, backtest) | **done** (waiting on Kozi's review of 20 cases) |
| 4 Power Map + people modules | **built** (pages private until the legal review; done-when needs data behind keys/blocked sites) |
| 5 Satellite + place modules | **built** (Plot Watch done-when met: 10/10) |
| 6 Watch (Cam Monitor, Disruptions, E5, Geo-Truth, Asset Tracker, Narrative Radar) | **done** (Cam Monitor 11k+ live; Geo-Truth 20/20; Rental Check 20/20) |
| 7 Advanced / watchdog modules (M3, M2, M6, W1, W5, W7, W6, W2, W8, M7, M8) | **done** (each with tests and a backtest or real-data demo) |
| 8 OSINT toolkit + front door + public site + journalist accounts | **done** |

## Phase 0 — done
- Core: models (28 tables), Alembic migrations 0001 schema + 0002 PostGIS (up/down tested on Postgres 16 and SQLite).
- Source archive (sha256, content-addressed, dedupe, verify).
- Entity resolution: Greek/Cyrillic → Latin, legal-suffix stripping, Fellegi–Sunter weights, auto-merge ≥0.95,
  review queue 0.80–0.95, people need ≥2 strong attributes, merges logged and undoable.
- Graph (igraph paths/communities/pagerank, ownership cycles), scoring (prob-OR, ≤2 per family, tiers, high needs 2 families),
  cases (union-find, 730-day window), alerts (Telegram/email/HMAC webhook, deduped), review (two-person rule, reasons, audit log).
- Source health: failures, silence, format changes → Telegram; daily summary.
- SSRF-safe fetcher (`core/netsafe.py`), used by every tool that fetches user URLs.
- Web: /health, review queue, case page, match review, archive download (reviewer-only), token login, CSP headers.
- CLI: migrate, init-db, reviewer-add/reset, health-check, daily-summary, alert-test, resolve, run-detectors, rescore, synth, worker, serve.
- Deploy: `deploy/install-base.sh` (idempotent; Postgres 16 + PostGIS, Redis, GDAL, venv, systemd web/worker/timers, Caddy site with validate + rollback), `deploy/env.example`.
- Tests: 28 passing (normalise, SSRF ×16, archive, ER, graph, scoring, cases+alerts+two-person, health, API).
- Synthetic dataset with planted patterns for every Phase 3 detector (T01–T11, C01/C03/C04, P01, N03, ER cases).

## Phase 1 — done
- **Link Check** (`engines/linkcheck`, `/tools/link-check`, `GET/POST /api/check`, `/r/<id>`): RDAP age + registrar, crt.sh first
  certificate, redirect chain (incl. page-refresh hops, short links expanded), lookalikes (punycode/mixed scripts, homoglyphs,
  typo/combo/subdomain squats vs 120 brands + Tranco top 10k), URL shape, page checks without scripts (login/card form on young
  domain, cross-domain form, brand-in-title mismatch, password over http, downloads, obfuscated JS), OpenPhish (+ URLhaus,
  PhishTank, Google Safe Browsing when keys are set), DNS. SSRF-safe. No access log; results stored only when Shared (7 days).
  Live-tested: google.com Safe 100, bit.ly expanded to github.com, OpenPhish entry Dangerous 0, fresh scam domain Dangerous.
- **Scam Radar** (`engines/scamradar`, `/tools/scam-radar`, `POST /api/scam`): extracts links, phones (libphonenumber, premium-rate
  detection), IBANs (mod-97 + length), sender; Link Check on each link; brand-vs-link mismatch; Claude classification when
  `ANTHROPIC_API_KEY` is set, else a local 7-language keyword model. **30 samples in 5 languages: 30/30.** Stores only
  anonymous daily totals (country, type, brand) for the scam-waves table.
- **Money Finder** (`/tools/money-finder`): MissingMoney.com + all 50 states + DC (from NAUPA's directory, each link tested
  2026-12-12; Indiana blocks server IPs but loads normally) + 8 federal sources. Name never leaves the browser (copied to
  clipboard on click); check-off list in localStorage. Monthly link re-test timer alerts Kozi on broken links.
- **Privacy Check** (`/tools/privacy-check`): iPhone Safety Check + Android steps, 10-point checklist; menu paths checked
  against Apple/Google help pages (Dec 2026).
- Timers: lists refresh hourly, Tranco daily, Money Finder links monthly. Tests: 67 passing.

## Phase 2 — done
- **E2 ingest** (`ingest/`): GLEIF (LEI, parents, daily per-country sync; name search via fuzzy completions), SEC EDGAR,
  EU VIES (on demand), UK Companies House (officers, PSC; needs free key), GEMI (Greek registry; endpoints from its
  official OpenAPI spec; needs key), OpenSanctions (API key, or opt-in non-commercial bulk), ICIJ Offshore Leaks (weekly
  bulk into `leak_node`/`leak_edge`). Every response is archived; health-tracked; missing keys are skipped and logged.
- **Entity resolution** upgrades: jurisdiction match, "same exact name in the same registry" (registries forbid duplicate
  live names), registered-agent postcodes (Delaware etc.) treated as uninformative, first-line address match, leading
  articles and dotted names normalised, new strong IDs (CIK, EIN, Companies House officer id).
- **Done-when check (recorded live data, offline test):** 20 well-known companies from SEC + GLEIF → 19 auto-merged,
  1 to the review queue (General Motors), **0 wrong merges**; decoys kept apart (Coca-Cola Australia vs US, Ford vs Ford
  Credit, Apple vs Apple Hospitality).
- **Detectors C01–C11** (one file each, versioned), each tested against a planted pattern; **C03 catches the planted fake
  competitors** (shared director + address + phone).
- **Real Company** (`/tools/company`, `/company/<id>`, `/api/company/*`): search by name, VAT, LEI, UK number or website;
  registration and status, owners/directors graph (public roles only, no birth dates), sanctions/PEP hits (≥2 attributes,
  never name alone), Offshore Leaks name matches (companies only), website safety via Link Check (feeds C02), public
  contracts, red flags with innocent explanations, sources.
- Timers: GLEIF sync daily, OpenSanctions daily (no-op unless enabled), ICIJ weekly. Tests: 85 passing.

## Phase 3 — done
- **Ingest:** Diavgeia (hourly by submission time via the advanced search; resumable day-by-day backfill): tenders (Δ.2.1),
  direct awards (Δ.1), awards (Δ.2.2), spending approvals (Β.2.1), payments (Β.2.2, business payees only; private
  individuals are dropped and redacted from our archived copy). TED v3 eForms (daily; month-window backfill): contract
  notices (deadline, estimate, urgency) and award notices (winners, values, bids received). Dev data: TED GR+CY
  2023-01 to 2026-10 (~98k award lines, ~31k tenders) plus 3 days of Diavgeia.
- **Detectors:** T01–T14, N01–N05, X01–X05 (one file each, versioned), each tested on a planted pattern; legal thresholds,
  election dates and holidays in `detectors/_calendar.py` (overridable via data/detector_config.json).
- **M4 Silent Edits:** scheduled re-fetch (daily < 60 days old, weekly older), before/after copies archived;
  **E01** silent change (0.9; 0.4 if an official new version), **E02** removed/revoked, **E03** backdated (file metadata),
  **E04** declaration edited (fed from Phase 4). **O2 Doc X-ray:** PDF/Office metadata (author, company, software, dates,
  tracked changes, hidden text) for decisions in flags; **E05** document authored by a private company.
- **Entity resolution at scale:** exact-name merge for organisations in one statement per group (same kind + country,
  no conflicting VAT/LEI, same city / no conflicting address; undoable per entity); TED/Diavgeia feeds reuse exact names.
- **Cases** now centre on companies (a big buyer no longer glues unrelated suppliers into one case); sole traders count
  as people for the two-person publishing rule. Implausible values (> €5bn, data errors) are ignored by detectors.
- **Real-data run** (3 min for ~100k contracts): 1 critical, 26 high, ~3,200 watch cases.
  **Review batch:** `docs/reports/review-batch-2026-12-12.md/.csv` (top 20 by tier then priority) → Kozi marks
  confirm/dismiss in the review queue; the confirmation rate is the Phase 3 quality number (pending).
- **Backtest OPEKEPE** (`docs/reports/backtest-99200301.md`): its procurement on Diavgeia is thin (240 records, €1.9m,
  most awards without a named winner). What lights up: 63% of spending without open competition (country top-10% starts
  at 37%), awards in the 60 days before the 2019 elections, spending spikes May–June 2019. The subsidy fraud itself is in
  the subsidy data (S detectors, Phase 5), not in procurement.
- Timers: Diavgeia hourly, TED daily, M4 daily, O2 daily, integrity run every 6 h. Tests: 117 passing.

## Phase 8 — done
Module guide with commands, rules and data licences: `docs/modules/osint.md`. Installer `deploy/install-osint.sh`.
Migration 0012. Timers: infra (weekly), media (weekly), gazette (daily), crypto (daily). Tests: 12 new (203 total).
- **O10 front door** (`/`): one search box that recognises organisations, people in public office (reviewers only until
  the legal review), websites, coordinates, IMO numbers, wallets and Diavgeia document ids; e-mail addresses, phone
  numbers and usernames are refused. Results grouped by type; graph explorer with "explain this link" (each step with
  its source). Live numbers: 101,798 contracts, 114,408 organisations, 46,915 source documents, 39,549 signals.
- **Public site:** `/cases` (only reviewed cases, two reviewers when a person is named), `/methods` (every check with
  its innocent explanations), `/corrections` (form; replies are published beside the case), aggregate stats.
  **Journalist accounts** (`cli reviewer-add NAME --role journalist`): `/leads` queue of confirmed cases with evidence,
  claim a lead; they cannot confirm, dismiss or publish (403), and unconfirmed cases are 404 for them.
- **O1 Infra X-ray:** dated snapshots (DNS over HTTPS, crt.sh, RDAP, analytics/ad ids on the page) → shared-account
  networks. First run on 144 Greek/Cypriot news sites: 7 networks; the 3 where both sides have a recorded owner are each
  one declared group (Antenna, Alter Ego, SKAI), the other 4 are leads (`docs/reports/infra-media-2026-12-12.md`).
  Parking nameservers and platform front-end IPs are excluded after this run showed them linking unrelated sites.
- **O3 Media Ownership:** 290 outlets in GR/CY from Wikidata, 81 with owners, 122 ownership links; owners' other
  companies, their public contracts and 2-step links to office holders. Owners who are people show as "a person" to the
  public until the legal review.
- **O4 Court & Gazette Watch:** 1,000 UK corporate insolvency notices (personal notices skipped before reading),
  name matching to our companies, watchlist alerts; CourtListener with a token.
- **O5 Crypto Trail:** 1,065 OFAC-listed addresses; 2-step exposure on Bitcoin (Blockstream) and Ethereum (Blockscout /
  Etherscan); CR04 flag for watched addresses. Demo: an unlisted Bitcoin address 1 step from an OFAC-listed one.
- **O8 Image & Video Lab:** file markers (AI generators, editors, C2PA), JPEG quality, error-level heat map (a pointer,
  never a verdict), thumbnail mismatch, first-seen in our data, reverse-search links, Geo-Truth hand-off. Nothing stored.
- **O9 Place Time Machine** (`/tools/place`): click a point → Sentinel-2 history (clearest scene per quarter), night
  lights, projects within 1 km, permits, footprints, ground movement, burn areas, cameras, disruptions, leaks, citizen
  tasks, promises, next satellite passes.
- Screenshots: `docs/reports/{front-door-desktop,front-door-mobile,search-desktop,place-desktop,crypto-desktop,media-desktop}-2026-12-12.jpg`.

## Phase 7 — done
Module guide: `docs/modules/watchdog.md`. Installer `deploy/install-watchdog.sh`. Migration 0011. Tests: 21 new.
- **M3 Fair Price** (`/tools/fair-price`): 4,622 unit prices from TED (per-lot); quantile model with conformal
  calibration. Out-of-fold false alarms 8–10%; a planted ×3 overprice is caught 59% (laptops), 41% (buildings), 34%
  (roads) (`fairprice-backtest`). Flags F01 69, F02 4, F03 73.
- **M2 Copy-Paste Consultants:** planted test 7 runs, error 0.1 percentage point, K01 5/5 found with 0 false alarms; real
  EU studies checked: 0% copied (`copypaste-backtest`).
- **M6 Promise Ledger:** 2,436 GOV.UK statements → 361 promises (77% precision on a 30-sample); statuses announced 294,
  abandoned 49, overdue 12, contracted 4, tendered 2 (`promises`).
- **W1 Mirror Gap:** EU exports of Common High Priority items vs 2021: Armenia ×13.7, Kyrgyzstan ×5.9 (US ×1.8,
  Switzerland ×1.3 for reference), Russia €320.5M → €2.7M a month; 56 MG02 flags. Codes created in HS2022 take their
  2021 baseline from the HS2017 code they came from, so they no longer show as false "new" flows (`mirrorgap`).
- **W5 Election Fingerprint:** Russia 2018 — whole-percent spike z = 15.6, 45 regions with the fingerprint, 7 regions
  beyond the national pattern; Russia 2012 z = 10.0; 5 clean simulated elections: 0 flags (`elections-validation`).
- **W7 Profit Shift Radar:** EU banks book 22.0% of profit in low-tax places with 10.6% of staff; PS01 216, PS02 96 (`profitshift`).
- **W6 Dirty Property Map:** UK overseas-owned titles × Price Paid × Register of Overseas Entities × sanctions (OCOD
  download needs a free gov.uk account — see open issues).
- **W2 Claim vs Plume:** 3,154 methane plumes, 956 sources; SBTi targets loaded (operator matching needs Overpass on the server).
- **W8 Double Dip (Moldova):** 7,359 IATI + 101 World Bank activities → 17 overlapping pairs (6 pass-through), 0 same place.
- **M7 Risk Forecast:** walk-forward test picked the simple persistence model (Spearman 0.411 vs 0.227 for the learned
  model; top-10% lift 1.8×); 502 forecasts, SHAP reasons (`risk-walkforward`).
- **M8 Citizen Check:** photo tasks at flagged project sites; faces and plates blurred on upload; EXIF place/time check.
- Reports in `docs/reports/*-2026-12-12.md`; screenshots `docs/reports/{watchdog-hub,elections,fairprice,mirrorgap}-desktop-2026-12-12.jpg`.

## Phase 6 — done
Module guide with commands, timers, keys, rules and data licences: `docs/modules/watch.md`.
- **Cam Monitor** (`/tools/cams`, public): 13,074 official cameras from Fintraffic, TfL, NYC DOT and nine US state DOTs
  (OpenTrafficCamMap entries kept only when the image comes from that state's DOT host). **Done-when met: 11,367 live**
  (≥10,000 needed) after liveness checks; 47 stale, the rest not yet checked or offline. Map clusters by zoom, search a
  place, filter by type/source, tap a camera for its auto-refreshing picture or HLS video; attribution strip.
  Screenshots: `docs/reports/cam-monitor-{desktop,mobile}-2026-12-12.jpg`.
- **Disruptions** (`/tools/watch`): USGS, GDACS, Meteoalarm, NWS, NASA FIRMS (key), ΔΕΔΔΗΕ scheduled power cuts for
  every Greek prefecture (geocoded to the town), GTFS-realtime alerts (feeds list), plus E5 camera events. Each event
  shows the next Sentinel-1/2 and Landsat passes over it (SGP4, swath and daylight).
- **E5 events-only vision:** YOLOX-nano on CPU (0.14 s per frame), counts + 8×8 grid + fire share; events: crowding,
  traffic stopped, possible fire. No plates, faces, crops or tracking. 40 NYC/TfL cameras analysed in the first run.
- **Geo-Truth** (`/tools/geo-truth`): upload photo/video + claimed place and time → sun position vs. shadows and
  brightness, skyline from the Copernicus DEM vs. the horizon you trace, weather at that hour, Sentinel-2 burn check
  for fire claims, EXIF and keyframes. **Done-when met: 20/20 correct** on a benchmark of 10 Wikimedia Commons photos with
  true and false claims (`docs/reports/geotruth-benchmark-2026-12-12.md`).
- **Asset Tracker:** 12,838 government/military aircraft (plane-alert-db), live positions from adsb.lol; sanctioned
  vessels, AIS gaps and ship-to-ship meetings when `AISSTREAM_API_KEY` is set.
- **Narrative Radar:** GDELT daily timelines per topic with spikes + our anonymous totals (GDELT rate-limited the sandbox;
  it runs on the server timer).
- **Rental Check validated (Phase 5 done-when): 20/20** on 10 real Athens listings (5 Airbnb, 5 Booking.com) and 10 scam
  pages from Phishing.Database (`docs/reports/rental-check-validation-2026-12-12.md`). Booking.com shows a robot check
  to automated readers, so those come back "unknown" (never a false alarm).
- CLI: cams-sync, watch-sync, vision-run, geotruth-bench. Timers: cams-sync 6 h, watch-sync 10 min, narrative daily,
  vision 10 min. Installer `deploy/install-watch.sh`. Migration 0010. Tests: 14 new (170 total).

## Phase 5 — built
- **E3 satellite engine** (`engines/sat`): Sentinel-2 L2A from Earth Search (AWS Open Data, no account), read as small
  windows of cloud-optimised GeoTIFFs through our own proxy-aware, SSRF-checked HTTP client (`cog.RangeFile`; GDAL's
  own downloader is bypassed). 20 m grid; clouds/shadows removed with SCL; NDVI, NDBI, NBR, brightness; per-pixel median
  composites; change kinds: **burn**, **cleared or built-up ground**, **vegetation loss**. Per-scene results cached
  (`sat_observation`). Copernicus Data Space (Sentinel-1 radar), VIIRS night lights (M5) and EGMS are key/login-gated.
- **Plot Watch** (`/tools/plot-watch`, reviewer login while in beta): draw a polygon; every new pass is compared with
  the same season last year; a change must show on **2 clear passes** (same pixels) before the alert (Telegram to the
  admin + before/after pictures). **Done-when met: 10/10 known changes detected within 2 clear passes**
  (8 EFFIS fires 2021–2025 incl. Evros, Evia, Rhodes, Cyprus; Giga Berlin forest clearing and factory build),
  median 6 days after the change: `docs/reports/plotwatch-backtest-2026-12-12.md`.
- **Ghost Projects:** Kohesio loader (EU cohesion projects; infrastructure categories; grants to private people are not
  stored); G01 paid-nothing-built, G02 completed-before-visible, G03 double funding, G04 impossible location (GISCO NUTS
  1:1M), V01 (M5 lights, needs `EARTHDATA_TOKEN`). Only physical works are checked (not supplies, studies, equipment).
  Finding: Greek Kohesio points are almost all municipality centroids (17 of 5.8k are site-level), so G01 has little to
  work on in GR; it needs site coordinates (Diavgeia/e-adeies or other countries' Kohesio data).
- **Subsidies:** NL parcel map loader (PDOK BRP, declared crop per parcel, no farmer names); S01 seasonal NDVI profile per
  parcel (one area read per season, zonal stats) + ESA WorldCover; S02–S07 run where claims link beneficiaries to parcels
  or amounts. First real run: 299 permanent-grassland parcels near Amsterdam, 0 flagged (median peak NDVI 0.86).
  Greece is added when OPEKEPE publishes parcels.
- **Permit Gap** pilot (New York City open data): 104k new-building permits/filings + 5.6k new footprints (2022+);
  **PG01**: 726 new buildings with no permit on the same building id or within 50 m (to review; innocent reasons listed).
- **W3 Burn-to-Build:** EFFIS burnt areas 2018–2025 for GR+CY (1,651 polygons with land cover and fire end date);
  BB01 planning decisions naming the place within 5 years, BB02 new built/cleared ground in the scar vs the first summer
  after the fire (big scars sampled with 25 squares), BB03 permit clusters, BB04 repeated fires (184 in GR/CY).
  First checks: Mati 2018 → 0.4 ha new ground over 553 ha sampled, 86% vegetation regrowth (below the flag line).
  Wording: "development after fire", never "arson".
- **W4 Ground Watch:** EGMS CSV reader (Kozi downloads tiles with his EU Login into `data/egms/`), OSM assets via
  Overpass (bridges, dams, tunnels, hospitals, schools), GW01–GW04 with the wording "measured movement; needs
  engineering inspection".
- **Rental Check** (`/tools/rental-check`, public): reads the listing safely, registration number formats (GR ΑΜΑ/ΜΗΤΕ,
  ES regional, FR, IT CIN, PT AL, NL Amsterdam; EU Reg. 2024/1028 from 20 May 2026), brand look-alike domains, off-
  platform payment words and links (Link Check), photo fingerprints reused across listings (we keep only hashes),
  price vs Inside Airbnb (`cli insideairbnb --city athens --url …`), Nominatim geocoding.
  Done-when met in Phase 6: 20/20 (see Phase 6 above).
- Leaflet 1.9.4 (BSD-2) vendored in `web/static/vendor/leaflet`; map tiles OSM, greyed to matte black.
- CLI: place-sync, sat-run, plot-backtest, s01-area, insideairbnb. Timers: place-sync weekly, Plot Watch every 6 h,
  satellite jobs daily. Migration 0009. Tests: 156 passing.

## Phase 4 — built
- **Ingest** (each source skips and logs itself when a key is missing or the site refuses us):
  - Wikidata P39 positions for GR + CY (party, body, dates; birth date for matching only, never shown).
  - HowTheyVote.eu: EP roll-call votes with sector from the responsible committee; votes kept for GR/CY MEPs.
  - UK Parliament members API (650 MPs) + Register of Interests → declarations with sectors.
  - US: Congress API (members, committee hearings → events; needs `CONGRESS_API_KEY`), LDA lobbying filings
    (optional `LDA_API_KEY`; lda.senate.gov unreachable from the dev sandbox), FEC contributions (employer companies only;
    individual donors' names are never kept), **STOCK Act** House PTRs trade by trade (owner as filed: self/spouse/joint/
    dependent; sector from SEC SIC codes, needs `SEC_USER_AGENT`).
  - EU Transparency Register (daily XML; XML 1.1 control characters cleaned): 305 GR/CY lobbies in dev.
  - Greek asset declarations (πόθεν έσχες): PDF parser (income, deposits, declared spouse) + Hellenic Parliament index
    loader. hellenicparliament.gr refuses cloud IPs (Akamai 403 from the sandbox); if it refuses the Oracle VM too the
    source stays skipped. We don't get around the block.
  - EU "Have your say" feedback (organisations only; citizens skipped and never stored) and EP report/opinion amendments.
- **Detectors** P01–P09 (one file each, synthetic plant + negative check each), L01/L02 (M1), SM01/SM03/SM12 (M9).
- **Politician page** `/power/person/<id>` + `/api/power/*`: offices, declarations, votes, company roles from registers,
  Money Moves, Circle Check, donations from organisations, lobby meetings, flags with innocent explanations, sources,
  correction form and right of reply (published next to the item). **Private until `POWER_PUBLIC=1`** (reviewer login
  needed), which stays off until the EU lawyer has checked it. Not in the public nav.
- **M10 Money Moves:** trades with filing delay, events in the 30 days after, P03 flags. Dev: 1,919 trades from 150
  House PTRs (2025). Crypto (publicly linked wallets / official tokens) is not built yet.
- **M11 Circle Check:** declared relatives (from declarations only) and people on the same company boards (registers).
  Relatives' names stay hidden until **two different reviewers** approve that link (audit-logged).
- **M9 Social Watch:** candidate accounts from Wikidata (X, Facebook, Instagram, TikTok, YouTube, Telegram, Bluesky,
  Mastodon) → a reviewer confirms each before any fetch. Bluesky (open), YouTube (key), Telegram public channels via the
  official API (key + one-time session on the server), Meta Ad Library (token). X only with a paid key.
  Followers/commenters are never stored, only totals.
- **M1 Lobby Fingerprint:** containment fingerprints + exact alignment; the proposal's own text, legal boilerplate and
  widely-shared phrases are masked. First real run on the AI Act: 1 match out of 771 amendments × 404 submissions
  (`docs/reports/lobbyprint-ai-act-2026-12-12.md`).
- **Person-match audit:** `cli person-audit` writes a 200-match review sheet (merges and strong-ID joins between
  sources, with the name each source used). Dev data has only 27 cross-source person joins (GR/CY MEPs: Wikidata ↔
  HowTheyVote); all 27 agree on name. Report: `docs/reports/person-audit-2026-12-12.csv`.
- **Done-when status:** pages work and show sources for every item, but the 10 "complete" pages need declarations
  (Greek parliament site blocked from here) and company roles (GEMI key); the 200-match audit needs those sources too.
  Best dev pages today: offices + EP votes + sources (60% complete).
- Timers: power-sync daily, social-sync every 4 h, social discovery weekly, Greek declarations weekly. Migrations 0006–0008.
  Tests: 143 passing.

## Choices made (defaults)
- Accent colour amber `#e0a32e` until War Monitor's CSS is available.
- App port 8090 (installer picks the next free port if taken).
- Installer targets Ubuntu/Debian; Oracle Linux would need a variant.
- Money Finder doesn't pre-fill names: no state site was verified to accept a name in the URL, so the name is copied for pasting.
- Scam-waves shows a table for now; the map comes with the shared map component (E4) in Phase 6.
- Google Safe Browsing Lookup API is non-commercial; switch to Web Risk if the tools are monetised.
- OpenSanctions bulk is non-commercial only (CC BY-NC); it stays off until `OPENSANCTIONS_BULK=1` or an API key is set.
- OpenCorporates (paid) not wired yet; `OPENCORPORATES_API_KEY` placeholder is ready.
- GLEIF company sync covers GR and CY by default (`COMPANY_SYNC_COUNTRIES`).

## Open issues
- **To go live, Kozi runs on the server:** `sudo bash deploy/install-base.sh` (Phases 0–5, all timers), then
  `install-watch.sh`, `install-watchdog.sh`, `install-osint.sh`; optional keys go in `/opt/suite/.env` (he edits it;
  nothing to paste in chat).
- Phase 8 keys (optional): `COURTLISTENER_TOKEN`, `ETHERSCAN_API_KEY`; `DOH_URL`, `OVERPASS_URL` only to change defaults.
- Phase 7 keys (optional): `BRAVE_API_KEY` (wider copy search), `COMTRADE_API_KEY` (non-EU mirror trade).
- Sandbox-only gaps that the server fills: Overpass (plume operators, footprints), Greek government sites (Akamai),
  Open-Meteo quota, The Gazette matches need UK companies (Companies House key).
- W6 needs the OCOD file (free gov.uk account, downloaded by Kozi into `data/ocod/`).
- The 20-case integrity review batch (`docs/reports/review-batch-2026-12-12.md`) still waits for Kozi; nothing is
  published until cases are reviewed.
- Phase 6 keys (optional): `FIRMS_MAP_KEY`, `AISSTREAM_API_KEY`, `GTFS_RT_FEEDS`, `NARRATIVE_TOPICS`.
- Phase 5 keys/logins (optional): `CDSE_CLIENT_ID/SECRET` (Sentinel-1 radar), `EARTHDATA_TOKEN` (VIIRS night lights),
  EGMS tiles (download with your EU Login into data/egms/).
- Phase 4 keys (all optional): `CONGRESS_API_KEY`, `LDA_API_KEY`, `YOUTUBE_API_KEY`, `META_AD_LIBRARY_TOKEN`,
  `TELEGRAM_API_ID/HASH`, `SEC_USER_AGENT` (your contact, for trade sectors). Power Map pages need the lawyer's OK
  before `POWER_PUBLIC=1`.
- SEC (company_tickers.json) returned 403 from the sandbox; trade sectors (and so P03) fill in on the server.
- UK Register of Interests is loaded per MP on demand; a full run is ~650 requests (run on the server).
- T01 fires on ~60% of Greek TED awards (single bidding is common in GR); alone it stays low/watch by design.
- C detectors need company enrichment (incorporation dates, owners) for TED/Diavgeia suppliers: GEMI key needed.
- Bid-level data (losing bids) isn't in TED/Diavgeia, so T10/N01 only work where a source publishes bids (KIMDIS/OCDS later).
- Diavgeia full backfill is slow (~30 decisions/s); run `python -m cli diavgeia-backfill --from 2021-01-01` on the server.
- Greek VIES was down (MS_UNAVAILABLE) during testing; the page says so instead of failing.
- GEMI and Companies House need keys from Kozi (free; GEMI needs an application).
- Not yet run on the real VM (needs Kozi to run `install-base.sh`).
- Telegram test alert needs Kozi's bot token in `/opt/suite/.env`, then `cli alert-test`.
- War Monitor frontend files not available here; style rules followed.
