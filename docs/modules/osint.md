# OSINT toolkit and front door (Phase 8)

| Module | Page | API | CLI / timer |
|---|---|---|---|
| O10 Unified Search + Graph (front door) | `/`, `/search` | `/api/search?q=`, `/api/graph/{id}`, `/api/graph/explain?a=&b=` | — |
| O1 Infra X-ray | `/tools/infra` | `/api/infra?domain=` (live, not stored), `/api/infra/clusters`, `POST /api/infra/crawl` (reviewers) | `infra-crawl` · Tue 02:10 |
| O3 Media Ownership | `/tools/media` | `/api/media/outlets`, `/api/media/outlet/{id}` | `media-sync` · Sat 04:20 |
| O4 Court & Gazette Watch | `/tools/courts` | `/api/gazette` | `gazette-sync` · daily 07:40 |
| O5 Crypto Trail | `/tools/crypto` | `/api/crypto/check?address=`, `/api/crypto/watched`, `POST /api/crypto/watch` (reviewers) | `crypto-sync`, `crypto-watch` · daily 05:50 |
| O8 Image & Video Lab | `/tools/image-lab` | `POST /api/imagelab` (multipart, ≤ 60 MB, nothing stored) | — |
| O9 Place Time Machine | `/tools/place` | `/api/place`, `/api/place/history`, `/api/place/scene` | — |
| Public site | `/cases`, `/cases/{id}`, `/methods`, `/corrections` | `/api/public/stats`, `/api/public/cases[/{id}]`, `/api/public/methods`, `POST /api/public/correction` | — |
| Journalist lead queue | `/leads` | `/api/leads`, `POST /api/leads/{id}/claim` | `reviewer-add NAME --role journalist` |

O2 Doc X-ray, O6 Asset Tracker and O7 Narrative Radar were built in earlier phases (engines/docxray, Watch).

## Install
```
sudo bash /opt/suite/app/deploy/install-osint.sh       # after install-base.sh (runs the 0012 migration)
python -m cli reviewer-add "Name Surname" --role journalist   # prints the journalist's access code once
```

## Commands
```
python -m cli media-sync --countries GR,CY
python -m cli infra-crawl --media                  # outlet websites (+ --file domains.txt, --refresh)
python -m cli gazette-sync --pages 10              # corporate insolvency notices, matches, watchlist alerts
python -m cli crypto-sync                          # OFAC addresses + exposure of watched addresses → CR04
python -m cli crypto-watch 0x… --label "Party X donations" --source-url https://partyx.example/donate
python -m pytest -q tests/test_phase8.py
```

## Optional keys
`COURTLISTENER_TOKEN` (US court opinions), `ETHERSCAN_API_KEY` (Ethereum history; Blockscout without it),
`DOH_URL` (DNS-over-HTTPS resolver for Infra X-ray), `OVERPASS_URL`.

## Rules built in
- **Scope:** organisations, public officials in their public role, places, infrastructure, documents, assets. The search
  refuses e-mail addresses, phone numbers and usernames; there is no face search, home-address look-up, breach data,
  dark-web search or device scanning.
- **People in search and graph** appear only for logged-in reviewers until the legal review turns `POWER_PUBLIC` on.
- **Nothing visitors look up is logged or stored** (Link Check, Infra X-ray live look-ups, Image Lab, wallet checks, place
  look-ups). Only domains the team chooses are crawled and kept.
- **Crypto:** known addresses only from public sources (OFAC list, reported scam lists, addresses published by their
  owners with a source link). We never name the owner of an anonymous wallet.
- **Gazette:** corporate notices only; personal insolvency and deceased-estate notices are skipped before they are read.
- **Image Lab:** AI generation is reported only from markers written in the file; error-level analysis is a heat map to
  look at, never a verdict.
- **Journalists** read confirmed cases with their evidence and can claim a lead; they cannot confirm, dismiss or publish.
- **Public cases** appear only after review (two reviewers when a person is named), each check with its innocent
  explanations; corrections and replies are published next to the case.

## Data sources and licences
| Source | Module | Licence / terms |
|---|---|---|
| DNS over HTTPS (Google Public DNS by default) | O1 | public resolver |
| crt.sh certificate transparency logs | O1 | free public service |
| RDAP (rdap.org bootstrap) | O1 | registry terms |
| Wikidata | O3, Power Map | CC0 |
| The Gazette (UK) | O4 | Open Government Licence v3.0 |
| CourtListener (Free Law Project) | O4 | free API, token |
| OFAC SDN list (US Treasury) | O5 | US public domain |
| Blockstream Esplora, Blockscout, Etherscan | O5 | public explorers / API terms |
| Sentinel-2 (Earth Search), NASA GIBS Black Marble | O9 | Copernicus open licence / NASA open data |
| OpenStreetMap tiles | O9 and maps | ODbL, tile usage policy |

## First runs on real data (12 Dec 2026)
- **O3:** 290 outlets in Greece and Cyprus from Wikidata, 81 with recorded owners, 122 ownership links (each with its
  source); 152 outlet websites queued for Infra X-ray.
- **O1:** see `docs/reports/infra-media-2026-12-12.md`.
- **O4:** 1,000 latest UK corporate insolvency notices; personal notices skipped. No matches yet in the sandbox (our
  company base there is Greek/Cypriot/EU); on the server they match UK companies from Companies House.
- **O5:** 1,065 OFAC-listed addresses (BTC 481, TRON 273+, ETH 213, mixers 47, others). Demo: an unlisted Bitcoin address
  (`3MWTsMbSvj…`) is one step from an OFAC-listed DPRK-linked address — shown with the transaction.
- **O8:** real Wikimedia photos come back "unclear" (metadata stripped, no file markers) — the honest answer; test files
  with Photoshop or Midjourney markers come back "signs of editing" and "likely AI-generated".
- **O9/O10:** search recognises coordinates, domains, IMO numbers, wallets and Diavgeia document ids; a click on a Greek
  project site lists 50 public projects within 1 km, 7 disruptions within 25 km and the next satellite passes.
