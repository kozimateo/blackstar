# Licences of dependencies and data

## Code dependencies (all permissive or LGPL-as-library)
| Package | Licence |
|---|---|
| FastAPI, Starlette, Pydantic, httpx, uvicorn | MIT / BSD |
| SQLAlchemy, Alembic | MIT |
| psycopg 3 | LGPL-3.0 (used as a library, unmodified) |
| redis-py, RQ | MIT / BSD-2 |
| RapidFuzz | MIT |
| phonenumbers | Apache-2.0 |
| dnspython | ISC |
| python-igraph | GPL-2.0+ — **note:** used server-side only, not distributed; swap for networkx if the suite is ever shipped as software |
| networkx, numpy, scikit-learn | BSD |

Transliteration (Greek ELOT 743, Cyrillic) is our own code; no GPL `unidecode`.
Open-source tools named in the specs (Splink, etc.) are reference only; the matching model is our own.

## Data sources
Each ingest module records its source, licence and terms in `ingest/<source>/README.md` when it is added.
No scraping behind logins or captchas.

## Street HUD and Road Radar (in-browser detection)
| Part | Licence |
|---|---|
| onnxruntime-web 1.20.1 (`web/static/vendor/ort/`) | MIT |
| YOLO11n model, exported to ONNX (`web/static/models/vehicles-yolo11n-416.onnx`) | AGPL-3.0 (Ultralytics). Serving it on a public site means the site's source must be offered to users under AGPL, or an Ultralytics Enterprise licence is needed. |

## Space imagery (Sky Sweep, Watch)
Earth day, night lights and clouds, Milky Way, Sun, Saturn and its rings, Jupiter, Neptune: Solar System Scope textures
(https://www.solarsystemscope.com/textures/), CC BY 4.0, based on NASA data. Credit is shown under each visual.
three.js r170 (`web/static/vendor/three/`): MIT.

## LiDAR scan (Places, Offshore Property, Risk Forecast)
`web/static/scans/sf-fidi.bin`: 1.35 M points from USGS 3D Elevation Program LiDAR, CA_SanFrancisco_1_B23, read from the
public EPT index on AWS (`usgs-lidar-public`). US Government work, public domain. Labels drawn on it are examples and say
nothing about the real buildings. Script: `tools/lidar/fetch.py`.

## Tool switcher wheel
`web/static/vendor/wheel/wheel.js`: from dev-portfolio-template by Pavan Joshi (https://github.com/pavanjoshi914/dev-portfolio-template),
MIT License, Copyright (c) 2026 Pavan Joshi. Licence text in `web/static/vendor/wheel/LICENSE`.

## Tool hub (/hub/)
`web/hub/`: dev-portfolio-template by Pavan Joshi (https://github.com/pavanjoshi914/dev-portfolio-template), MIT License,
Copyright (c) 2026 Pavan Joshi (`web/hub/LICENSE`). Configured with Black Star's tools; GitHub stats replaced with tool facts.
