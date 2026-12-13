# Profit Shift Radar (W7): first run on real data, 12 Dec 2026

**Data.** Public country-by-country reports of 36 EU banking groups (CRD IV disclosures, 2014-2020, 6,587 lines;
EU Tax Observatory dataset, Barake 2022). From financial years 2024/25 the EU public CbCR directive extends this to every
large group; those reports load through the same template (`profitshift-load --csv`). Statutory rates: OECD Corporate
Tax Statistics; low-tax = statutory ≤ 12.5%, no corporate tax, EU non-cooperative list, or a documented profit-shifting
destination (Tørsløv, Wier & Zucman).

**Headline.** The banks booked **22.0%** of their profits in low-tax jurisdictions where
**10.6%** of their staff work; median profit per employee there €116,562
vs €63,487 elsewhere — the same picture as the published research on these
reports (Aliprandi et al. 2021; Fatica & Gregori 2021).

**Flags:** PS01 216 (profit share > 2× staff share in a low-tax jurisdiction, ≥ €10M), PS02 96
(effective tax < 5% on large profits), PS03 0 (needs related-party revenue, which bank reports don't publish;
the EU template does).

**Profit magnets (all years):**

| Jurisdiction | Groups | Profit share | Staff share | Profit ÷ staff share | Effective tax | Low-tax because |
|---|---|---|---|---|---|---|
| SAU | 6 | 0.26% | 0.00% | 26.2 | 0.029 |  |
| LUX | 29 | 3.46% | 0.55% | 6.31 | 0.151 | documented profit-shifting destination |
| NZL | 5 | 0.12% | 0.03% | 4.52 | 0.272 |  |
| NOR | 13 | 1.33% | 0.30% | 4.48 | 0.219 |  |
| CYM | 15 | 0.04% | 0.00% | 4.33 | -0.019 | no general corporate income tax |
| IRL | 23 | 1.27% | 0.30% | 4.18 | 0.08 | statutory rate 12.5% |
| JPN | 16 | 0.62% | 0.15% | 4.13 | 0.276 |  |
| BMU | 5 | 0.09% | 0.02% | 3.92 | 0.0 | no general corporate income tax |
| HKG | 21 | 7.36% | 1.92% | 3.83 | 0.115 | documented profit-shifting destination |
| QAT | 7 | 0.07% | 0.02% | 3.81 | 0.081 | statutory rate 10% |
| GGY | 10 | 0.16% | 0.04% | 3.67 | 0.092 | no general corporate income tax |
| MUS | 9 | 0.19% | 0.05% | 3.53 | 0.042 | documented profit-shifting destination |

**Groups with the largest gap in 2019 (profit share in low-tax places minus staff share there):**

| Group | Profit share low-tax | Staff share low-tax | Gap | Flags |
|---|---|---|---|---|
| Nord LB | 77.8% | 4.4% | 73.4% | 1 |
| Monte dei Paschi | 50.0% | 0.1% | 49.9% | 0 |
| HSBC | 68.0% | 18.6% | 49.3% | 2 |
| Deutsche Bank | 31.6% | 8.5% | 23.1% | 3 |
| Barclays | 21.4% | 3.8% | 17.6% | 4 |
| Standard Chartered | 34.2% | 21.9% | 12.3% | 3 |
| Intesa Sanpaolo | 15.7% | 5.7% | 9.9% | 2 |
| Société Générale | 23.4% | 14.9% | 8.6% | 3 |

Innocent reasons on every case: holding and treasury functions need few staff, loss carry-forwards, accrued vs paid tax,
one-off gains. Tiny-staff jurisdictions (a few employees) give very high ratios and are read with care.
