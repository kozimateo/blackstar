# Plot Watch backtest: 10 known changes

Each case: a 600 m × 600 m plot over a place that changed; checking starts the day after the change was complete
(for fires: EFFIS end date). Detected = alert confirmed on the **first two clear Sentinel-2 passes** after that
(a change must show on 2 clear passes before we alert).

| Change | Complete | Detected | Kind reported | Confirmed | Days after | Changed area |
|---|---|---|---|---|---|---|
| Fire Έβρος (2023-08-19 to 2023-09-11) | 2023-09-11 | yes | burn | 2023-09-14 | 3 | 13.7 ha |
| Fire Εύβοια (2021-08-03 to 2021-08-11) | 2021-08-11 | yes | burn | 2021-08-16 | 5 | 19.5 ha |
| Fire Ρόδος (2023-07-18 to 2023-07-27) | 2023-07-27 | yes | burn | 2023-08-02 | 6 | 22.6 ha |
| Fire Ηλεία (2021-08-04 to 2021-08-12) | 2021-08-12 | yes | burn | 2021-08-21 | 9 | 21.0 ha |
| Fire Κύπρος (2025-07-23 to 2025-07-24) | 2025-07-24 | yes | burn | 2025-07-31 | 7 | 19.2 ha |
| Fire Δυτική Αττική (2023-07-17 to 2023-07-23) | 2023-07-23 | yes | burn | 2023-07-27 | 4 | 19.7 ha |
| Fire Ανατολική Αττική (2024-08-11 to 2024-08-18) | 2024-08-18 | yes | burn | 2024-08-27 | 9 | 19.6 ha |
| Fire Δυτική Αττική (2021-08-16 to 2021-08-23) | 2021-08-23 | yes | burn | 2021-09-10 | 18 | 10.2 ha |
| Forest cleared for Tesla Giga Berlin | 2020-03-01 | yes | burn | 2020-03-14 | 13 | 11.8 ha |
| Tesla Giga Berlin main building | 2020-08-15 | yes | built_up | 2020-08-21 | 6 | 13.0 ha |

**Result: 10/10 detected within 2 clear passes** (median 7 days after the change).

Sources: fire polygons and dates from EFFIS (Copernicus); Giga Berlin forest clearing (Feb 2020) and factory construction
(summer 2020) from public reporting. Imagery: Sentinel-2 L2A via Earth Search (AWS Open Data).

Notes: the forest clearing was reported as "burn" in this run because wet cleared soil looks dark on one pass; the
rule now reports a burn only when both passes agree (otherwise "cleared or built-up ground"). Fires lasting days are
checked from their end date; a pass during the fire is often smoke-covered and is skipped as cloudy.
