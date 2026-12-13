# Watchdog (Phase 7): advanced and watchdog modules

Hub page: `/tools/watchdog`. Each module has its page, JSON API, detectors (flags go to the reviewer queue like all
other flags), CLI command, timer and a backtest/validation report in `docs/reports/`.

| Module | Page | Detectors | CLI | Report |
|---|---|---|---|---|
| M3 Fair Price | /tools/fair-price | F01-F03 | `fairprice-sync`, `fairprice-backtest` | fairprice-backtest-2026-12-12.md |
| M2 Copy-Paste Consultants | /tools/copy-paste | K01-K04 | `report-add`, `copypaste-run` | copypaste-backtest-2026-12-12.md |
| M6 Promise Ledger | /tools/promises | R01-R03 | `promises-sync` | promises-2026-12-12.md |
| W1 Mirror Gap | /tools/mirror-gap | MG01-MG03 | `mirrorgap-sync` | mirrorgap-2026-12-12.md |
| W5 Election Fingerprint | /tools/elections | EF01-EF06 | `elections-load`, `elections-run` | elections-validation-2026-12-12.md |
| W7 Profit Shift Radar | /tools/profit-shift | PS01-PS03 | `profitshift-load` | profitshift-2026-12-12.md |
| W6 Offshore Property | /tools/property | DP01-DP04 | `property-sync` | (needs the HMLR file) |
| W2 Claim vs Plume | /tools/plumes | CP01-CP03 | `plumes-sync` | plumes in this guide |
| W8 Double Dip | /tools/double-dip | DD01-DD03 | `doubledip-sync` | doubledip in this guide |
| M7 Risk Forecast | /tools/risk | (forecast, no flags) | `risk-run` | risk-walkforward-2026-12-12.md |
| M8 Citizen Check | /tools/citizen-check | (verifies G/R cases) | `citizen-tasks` | tests |

## Install
```
sudo bash /opt/suite/app/deploy/install-watchdog.sh      # after install-base.sh; migration 0011 runs with the base upgrade
```

## Commands
```
python -m cli fairprice-sync --years 2023-2026             # TED priced awards → normalise → calibrated quantile models → F01-F03
python -m cli fairprice-backtest                           # planted overpricing ×1.5/×2/×3 per category
python -m cli report-add --url https://…/study.pdf --title "…" --buyer "Ministry …" --value 120000 --cpv 79400000 --year 2024
python -m cli copypaste-run [--all]                        # (re)check stored reports
python -m cli promises-sync --since 2019-01-01             # GOV.UK statements → promises → Contracts Finder/TED links → status
python -m cli mirrorgap-sync --years 2023,2024             # Comext: CHP monthly exports + EU mirror trade
python -m cli elections-load --election gr-parl-2023-06 --file results.csv \
      --map '{"region":"Περιφέρεια","station":"Τμήμα","registered":"Εγγεγραμμένοι","cast":"Ψήφισαν","valid":"Έγκυρα","parties":["ΝΔ","ΣΥΡΙΖΑ","ΠΑΣΟΚ"]}'
python -m cli elections-run --election gr-parl-2023-06 --previous gr-parl-2023-05
python -m cli profitshift-load --csv cbcr.csv               # EU public CbCR template rows (see engines/profitshift)
python -m cli property-sync                                # after putting OCOD/Price Paid files in data/property/
python -m cli plumes-sync --sbti data/ext/sbti_companies.xlsx
python -m cli doubledip-sync --countries MD,UA
python -m cli risk-run                                     # monthly: walk-forward, forecast, SHAP reasons, map positions
python -m cli citizen-tasks                                # open Citizen Check tasks for undecided G/R cases
python -m pytest -q tests/test_phase7.py
```

## Timers (deploy/systemd)
fairprice (Sun 03:20), promises (daily 04:40), mirrorgap (15th of the month), plumes (Mon 02:30), doubledip (1st),
risk (2nd), citizen (daily 06:10), copypaste (daily 01:40).

## Optional keys (`/opt/suite/.env`, edit yourself)
`BRAVE_API_KEY` (web-search snippets for Copy-Paste), `COMTRADE_API_KEY` (partner-side trade outside the EU),
`COMPANIES_HOUSE_API_KEY` (Register of Overseas Entities owners), `OVERPASS_URL` (map operator lookups; default
overpass-api.de). Missing key → that part is skipped and logged.

## Files you download yourself (never behind our login)
- HM Land Registry "Overseas companies that own property" (OCOD) full file and monthly change files → `data/property/`
  (free HMLR account). Price Paid Data yearly files `pp-YYYY.csv` → same folder.
- Official election result tables where the election authority blocks automated reading → load with `elections-load`.

## Rules built in
- Public bodies and companies only. M7 never rates a person. W5 always says "statistical anomaly, needs checking".
- W6 shows owners that are companies; people appear only as registered beneficial owners or listed sanctioned persons
  or public officials (public role). Name matches are leads, not identity.
- M8: opt-in, a nickname, area rounded to ~1 km; tasks only at public works sites (never housing or homes); photos are
  checked (own GPS and time, Geo-Truth daylight/weather, duplicates), faces/heads and number-plate areas blurred, metadata
  stripped; only the blurred copy is stored; 3 agreeing photos from different people = verified.
- Copied-text checks record failed source requests and show "check incomplete" rather than a false 0%.

## Data sources and licences
| Source | Module | Licence / terms |
|---|---|---|
| TED contract notices (search API) | M3, M2 | EU Publications Office, reuse with attribution |
| Eurostat HICP, PPP price level indices, exchange rates, Comext DS-045409 | M3, W1 | © European Union, reuse with attribution |
| Open-Meteo elevation (Copernicus DEM 90 m) | M3 terrain | CC BY 4.0 |
| Wikipedia (API) | M2 | CC BY-SA 4.0 (only matched passages shown, with link) |
| Brave Search API (optional) | M2 | its terms |
| GOV.UK content and search API | M6 | Open Government Licence v3.0 |
| UK Contracts Finder (OCDS) | M6 | Open Government Licence v3.0 |
| UK/EU Common High Priority items list | W1 | Open Government Licence v3.0 |
| Official polling-station results (CEC Russia via dkobak/elections; ypes.gr) | W5 | official public data |
| EU Tax Observatory banks' CbCR dataset | W7 | research dataset, cite Barake (2022) |
| OECD Corporate Tax Statistics | W7 | OECD terms, attribution |
| HM Land Registry OCOD / Price Paid | W6 | HMLR licence / OGL |
| Companies House API | W6 | OGL |
| Carbon Mapper plume catalogue | W2 | CC BY 4.0, attribution |
| Science Based Targets initiative dashboard | W2 | free use with attribution |
| OpenStreetMap (Overpass) | W2 | ODbL |
| EU ETS Union Registry verified emissions | W2 | © European Union |
| IATI via d-portal | W8 | donors' open licences (mostly CC BY / ODC) |
| World Bank projects API | W8 | CC BY 4.0 |
| Kohesio | W8, M7 | © European Union |
| YuNet face detector (OpenCV Zoo) | M8 | MIT |
| SHAP | M7 | MIT |

## Plumes and Double Dip: first runs
- **Claim vs Plume:** 3,154 methane/CO₂ plumes over Europe loaded (Carbon Mapper), grouped into 956 sources; SBTi
  claims loaded. Operator lookups use the Overpass API, which refuses the sandbox; they run on the server timer, after
  which CP01 matches repeated leaks to companies with net-zero/SBTi claims (tested offline).
- **Double Dip (Moldova):** 7,359 IATI activities + 101 World Bank projects; 17 cross-donor pairs (6 likely pass-through) with similar text and
  overlapping years after treating one government's agencies as one donor. None shares a precise site (most IATI
  locations are country-level), so no DD01 flag; pairs are listed on the page for reading.
