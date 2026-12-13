# Watch (Phase 6): Cam Monitor, Disruptions, E5 vision, Geo-Truth, Asset Tracker, Narrative Radar

Pages: `/tools/cams` (Cam Monitor), `/tools/watch` (Disruptions + passes + aircraft + narrative), `/tools/geo-truth`.

## Install on the server
```
sudo bash /opt/suite/app/deploy/install-watch.sh     # after install-base.sh
```
It installs onnxruntime, sgp4, websockets and gtfs-realtime-bindings, downloads YOLOX-nano (Apache-2.0) into
`/opt/suite/data/models/`, loads every camera catalogue, runs liveness, picks 200 busy city cameras for E5, and enables
the timers below.

## Commands
```
python -m cli cams-sync                      # all camera catalogues + up to 30 liveness rounds of 600
python -m cli cams-sync --only tfl,nyc --rounds 2
python -m cli watch-sync                     # earthquakes, disasters, weather, fires, power cuts, transit, aircraft, orbits
python -m cli watch-sync --only hedno        # one source
python -m cli watch-sync --narrative         # + GDELT daily timelines for NARRATIVE_TOPICS
python -m cli vision-run --pick 200          # mark 200 live NYC/TfL cameras for E5 and analyse them
python -m cli vision-run --limit 200         # analyse cameras already marked vision=true
python -m cli geotruth-bench                 # 20-claim Geo-Truth benchmark (docs/reports/geotruth-benchmark-*.md)
python -m pytest -q tests/test_phase6.py
```

## Timers (deploy/systemd)
| Timer | When | Does |
|---|---|---|
| suite-cams-sync | every 6 h | catalogues + liveness (oldest-checked cameras first) |
| suite-watch-sync | every 10 min | disruptions, gov/mil aircraft, orbits (TLE cached 12 h) |
| suite-watch-narrative | daily 05:50 | GDELT topic timelines + spikes |
| suite-vision-run | every 10 min | E5 counts on vision cameras, events into Disruptions |

## Optional keys (`/opt/suite/.env`, edit yourself)
`FIRMS_MAP_KEY` (NASA active fires), `AISSTREAM_API_KEY` (ships), `GTFS_RT_FEEDS` (`name=url,name=url`),
`NARRATIVE_TOPICS` (`topic;topic`), `E5_BACKEND` (`yolox` default; `ultralytics` reuses LPR-HUD's YOLO11 detector in
predict-only mode, AGPL-3.0: only if you accept that licence). Missing key → that source is skipped and logged.

## Rules built in
- **Cameras:** official public feeds only (transport agencies). OpenTrafficCamMap entries are kept only when the image
  host belongs to that state's DOT (`OFFICIAL_HOSTS`); others are dropped. Each source's attribution is shown on the map.
  Snapshots are proxied with a cache (no more often than the camera updates), redirects to another host are refused,
  no script from a camera page is ever run.
- **E5 vision is events-only:** counts of people and vehicles, an 8×8 occupancy grid, fire-colour share. No plates, no
  faces, no crops, no tracking between frames; images are analysed in memory and not kept. `cam_stat` has no image
  column. LPR-HUD itself stays private; only its detector call (predict, not track) is reused behind `E5_BACKEND`.
- **Asset Tracker:** aircraft of governments and armed forces only (plane-alert-db categories; private-owner categories
  dropped); ships = sanctioned-vessel lists + AIS gaps / ship-to-ship meetings. No private people.
- **Geo-Truth:** the upload is analysed in memory and not stored (40 MB cap).
- **Narrative Radar:** GDELT daily volume + our own anonymous daily totals; no user content.

## Data sources and licences
| Source | Use | Licence / terms |
|---|---|---|
| Fintraffic Digitraffic weather cameras | Cam Monitor (FI) | CC BY 4.0, attribution "Fintraffic / digitraffic.fi" |
| Transport for London JamCams | Cam Monitor (London) | TfL open data, attribution "Powered by TfL Open Data" |
| NYC DOT traffic cameras | Cam Monitor (NYC) | NYC Open Data terms |
| State DOT cameras via OpenTrafficCamMap list (AL, CA, DE, HI, IN, KY, OH, TN, WA) | Cam Monitor (US) | list: MIT; images: each DOT's public-use terms |
| USGS earthquake feed | Disruptions | US public domain |
| GDACS | Disruptions | EC JRC, free reuse with attribution |
| Meteoalarm (EUMETNET) | Disruptions | CC BY 4.0, attribution |
| US National Weather Service alerts | Disruptions | US public domain |
| NASA FIRMS | Disruptions (fires) | NASA open data, key required |
| ΔΕΔΔΗΕ (HEDNO) scheduled outages | Disruptions (GR power cuts) | public notices, attribution |
| GTFS-realtime alerts | Disruptions (transit) | each operator's open-data licence |
| CelesTrak GP data (+ ivanstanojevic.me mirror) | satellite passes | free public data |
| Copernicus DEM GLO-30 (AWS Open Data) | Geo-Truth skyline | Copernicus licence, attribution "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA" |
| Open-Meteo historical weather | Geo-Truth weather | CC BY 4.0 |
| Sentinel-2 L2A (Earth Search) | Geo-Truth fire/burn | Copernicus open licence |
| plane-alert-db | Asset Tracker aircraft list | ODbL 1.0 (share-alike on the derived list) |
| adsb.lol | Asset Tracker positions | ODbL 1.0 |
| aisstream.io | ships (key) | their terms |
| GDELT 2.0 DOC API | Narrative Radar | free, cite GDELT |
| YOLOX-nano weights (Megvii) | E5 | Apache-2.0 |
| hls.js 1.5.20 | Cam Monitor video | Apache-2.0 |
