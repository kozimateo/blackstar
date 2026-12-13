# Election Fingerprint (W5): validation, 12 Dec 2026

**Data.** Two elections with documented anomalies: Russian presidential elections of 2012 and 2018, official CEC
polling-station tables (95,415 and 97,699 stations; as published, collected by S. Shpilkin, dkobak/elections), and
five clean synthetic elections (10 regions × 600 stations each, binomial voting around smooth regional means) to measure
false alarms. Greek results (ekloges.ypes.gr) are blocked to automated readers from the sandbox; the generic CSV loader
takes them on the server (`elections-load --format csv --map …`).

**Tests (all published methods):** EF01 turnout × winner-share fingerprint, judged against the region's own cloud and
against the country's cloud (Klimek et al. 2012); EF02 whole-percent spikes vs binomial resampling (Kobak et al. 2016);
EF03 last digits of counts ≥ 100; EF04 100% stations; EF05 change beyond the national swing (2018 vs 2012); EF06
reporting time (not published in these tables). Region-level α = 0.001.

| Election | Regions | National 80/80 corner (obs vs exp) | National whole-% spikes | Last digits p | EF01 regions | EF02 | EF03 | EF04 | EF05 |
|---|---|---|---|---|---|---|---|---|---|
| ru-pres-2018 | 87 | 21,758 vs 8,812 | z = 15.59 | 6.0e-10 | 45 | 7 | 0 | 68 | 13 |
| ru-pres-2012 | 85 | 12,243 vs 2,299 | z = 10.02 | 3.2e-26 | 50 | 6 | 1 | 71 | 0 |
| sim-clean-0 | 10 | 0 vs 0 | z = -0.15 | 2.2e-02 | 0 | 0 | 0 | 0 | 0 |
| sim-clean-1 | 10 | 0 vs 0 | z = 1.66 | 5.9e-01 | 0 | 0 | 0 | 0 | 0 |
| sim-clean-2 | 10 | 0 vs 1 | z = 2.91 | 1.6e-01 | 0 | 0 | 0 | 0 | 0 |
| sim-clean-3 | 10 | 0 vs 0 | z = -1.07 | 5.9e-01 | 0 | 0 | 0 | 0 | 0 |
| sim-clean-4 | 10 | 0 vs 0 | z = 0.02 | 7.2e-01 | 0 | 0 | 0 | 0 | 0 |

**False alarms:** 0 flags of any kind on the 5 clean elections (50 regions × 6 tests).

**Russia 2018, regions with the largest share of 80%/80% stations against the country's cloud:**
Кабардино-Балкарская Республика (99%), Республика Тыва (94%), Чеченская Республика (86%), Республика Дагестан (79%), Карачаево-Черкесская Республика (77%), Кемеровская область (76%), Республика Мордовия (74%), Ямало-Ненецкий автономный округ (73%), Республика Северная Осетия - Алания (69%), Республика Ингушетия (66%), Республика Татарстан (Татарстан) (66%), Чукотский автономный округ (64%).
**Whole-percent spikes (EF02), 2018:** Карачаево-Черкесская Республика, Кемеровская область, Краснодарский край, Республика Дагестан, Республика Северная Осетия - Алания, Республика Татарстан (Татарстан), Ставропольский край — the same regions the published analyses single out
(Kobak, Shpilkin & Pshenichnikov). Nationally the whole-percent excess is z = 15.59 (2018) and
z = 10.02 (2012).

**Caveats shown on every case:** special stations (hospitals, military units, prisons, ships) behave differently; real
mobilisation can raise turnout and the winner's share together; data entry errors. EF04 is sensitive in a country with
many tiny or closed stations, so it carries a low weight. Every result reads "statistical anomaly, needs checking".
