# Mirror Gap (W1): first run on real data, 12 Dec 2026

Data: Eurostat Comext DS-045409 — monthly EU exports (EU27 as one reporter) of the 50 Common High Priority (CHP)
items (HS6, the battlefield list) to 11 transit countries, Russia, Belarus and two reference partners (296,708 rows,
months up to 2026-09); annual HS2 trade between all EU members in both
directions as each declares it (231,606 rows, 2023-2024).

## MG02 transit spikes (CHP exports vs 2021 average, last 12 months)
All 50 CHP items together, € per month:

| Partner | 2021 | last 12 months | change |
|---|---|---|---|
| Armenia | €1.4M | €18.7M | ×13.7 |
| Kyrgyzstan | €0.3M | €2.0M | ×5.9 |
| Mongolia | €0.5M | €1.0M | ×2.0 |
| UAE | €117.1M | €225.9M | ×1.9 |
| United States (reference) | €1,536.8M | €2,816.5M | ×1.8 |
| Georgia | €2.7M | €5.0M | ×1.8 |
| Azerbaijan | €4.1M | €7.3M | ×1.8 |
| Türkiye | €208.5M | €371.0M | ×1.8 |
| Serbia | €44.4M | €72.7M | ×1.6 |
| Kazakhstan | €15.5M | €24.1M | ×1.6 |
| Uzbekistan | €4.1M | €5.7M | ×1.4 |
| Switzerland (reference) | €332.4M | €440.2M | ×1.3 |
| Tajikistan | €1.5M | €0.2M | ×0.2 |
| Russia (sanctioned) | €320.5M | €2.7M | ×0.0 |
| Belarus (sanctioned) | €15.3M | €0.1M | ×0.0 |

The pattern documented by the EU, the UK and researchers since 2022 shows up directly in the official data: CHP
exports to Russia collapsed while exports to Armenia (×13.7) and Kyrgyzstan (×5.9) jumped far beyond the growth of
trade with the reference partners (US ×1.8, Switzerland ×1.3).

**Correction made during the run.** Six CHP codes (880730, 852589, 854149, 854151, 854159, 854800) were created in
HS2022, so they have no 2021 data and first showed up as "new" flows (e.g. aircraft parts to the UAE). Their 2021
baseline now comes from the HS2017 code they were split from (WCO correlation: 880330, 852580, 854140, 854150,
854890). Those old codes are wider (854140 also held solar cells and LEDs), so these ratios are conservative. The table
above and the flags below use the corrected baselines; MG01–MG03 and PS01–PS03 now withdraw flags a re-run no longer
finds (unless a case already uses them).

**56 item-country pairs flagged** (×3 and ≥ €1M a year, or a flow from zero). Largest extra flows:

| Partner | HS6 | Item | €/month 2021 | €/month now | × |
|---|---|---|---|---|---|
| United Arab Emirates | 847150 (tier 3A) | Processing units other than those of subheading 8471.41 | €21,736,082 | €65,850,059 | ×3.0 |
| Armenia | 847150 (tier 3A) | Processing units other than those of subheading 8471.41 | €267,080 | €14,293,302 | ×53.5 |
| Türkiye | 852691 (tier 2) | Radar apparatus, radio navigational aid apparatus and r | €3,665,104 | €15,603,997 | ×4.3 |
| Serbia | 854239 (tier 1) | Electronic integrated circuits: Other | €1,306,501 | €5,920,171 | ×4.5 |
| United Arab Emirates | 851769 (tier 3A) | Other apparatus for the transmission or reception of vo | €1,233,901 | €3,720,128 | ×3.0 |
| Armenia | 851762 (tier 2) | Machines for the reception, conversion, and transmissio | €362,184 | €2,366,576 | ×6.5 |
| Türkiye | 901380 (tier 3B) | Lasers, other than laser diodes; other optical applianc | €211,786 | €2,063,097 | ×9.7 |
| Türkiye | 854232 (tier 1) | Electronic integrated circuits: Memories | €645,547 | €2,162,688 | ×3.4 |
| Türkiye | 901310 (tier 3B) | Lasers, other than laser diodes; other optical applianc | €197,600 | €1,366,444 | ×6.9 |
| Türkiye | 853221 (tier 2) | Other fixed capacitors: Tantalum capacitors | €149,882 | €1,317,133 | ×8.8 |

## MG03 unit price
9 item-partner pairs with € per kg ×5 away from the item's median across partners (≥ €1M) — e.g. the
first: MN HS 852691 at €13,033.77/kg vs median €532.74/kg.
Different product mixes inside one HS6 code explain many of these; they are leads, weak alone.

## MG01 mirror gaps between EU members (2024, HS2)
34,303 exporter-importer-chapter pairs compared (exports raised 7% for CIF/FOB). 40 flagged
on the latest year (complete mismatch, ≥ €10M). The largest are well-known statistical asymmetries (pharmaceuticals
attributed to a different partner country, aircraft and goods in transit): MG01 keeps a low weight (0.3) and lists those
innocent reasons on every case.

Limits: trade data lags by months and is revised; the partner side for non-EU countries needs UN Comtrade
(`COMTRADE_API_KEY`) and is not used yet, so MG02 can't yet check that the transit country's own imports stayed flat.
