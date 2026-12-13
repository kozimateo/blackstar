# Fair Price (M3): backtest, 12 Dec 2026

**Comparables.** Contract-award notices from TED for the start set (laptops CPV 30213*, roads 45233*, buildings
45210000/45213150/45214*/45215*), 2022-2026, all EU/EEA buyers: 89,329 notices read, 4,512 priced (one lot, a value,
and a quantity read from the lot text: devices, km or m²). Pre-2024 notices carry only a title, so most priced lots are
eForms notices (2024+). Values in other currencies converted with Eurostat annual rates, put in 2025 euros (HICP) and
divided by the country's price level for that kind of good (Eurostat PLI: electrical and optical equipment, civil
engineering, non-residential buildings). Lots whose real unit price falls outside a sanity band are kept but not used
(they mix other items or the quantity was misread).

**Model.** Gradient-boosted quantile regression (median, 75th, 90th percentile) of the log real unit price on quantity,
sub-type (CPV), year, procedure, number of bids and lanes (roads); predictions are out-of-fold (5 folds), then
conformally calibrated so that 10% of prices sit above the 90th percentile. Terrain classes per NUTS3 come from
elevation data; in this run the elevation API's daily quota was used up in the sandbox, so terrain was "unknown"
(the server run fills it).

**Backtest (planted overpricing).** Held-out contracts priced normally were multiplied by 1.5, 2 and 3; share that F01
then flags (above the 90th percentile with at least 15 comparables). False alarm rate = share of all real contracts
with 15+ comparables above the 90th percentile.

| Category | Priced (used) | With 15+ comparables | Median (2025 €, EU level) | Spread (log IQR) | False alarms | ×1.5 | ×2 | ×3 |
|---|---|---|---|---|---|---|---|---|
| Laptops | 184 | 147 | 1,573 € per device | 0.922 | 10% | 17% | 36% | 59% |
| Buildings (schools, hospitals, offices) | 813 | 408 | 756 € per m² | 1.335 | 8% | 15% | 25% | 41% |
| Roads | 449 | 244 | 666,655 € per km | 1.725 | 9% | 5% | 18% | 34% |

**Reading.** Laptops are the cleanest category (a device is a device): a contract priced 3× the norm is caught 6 times
in 10. Roads and buildings vary much more for real reasons (new motorway vs resurfacing, hospital vs school, site
conditions) and because notice texts mix lengths and areas of several works, so only gross overpricing (×3 and up) is
caught reliably and F01 keeps a moderate weight. The biggest gain will come from reading quantities in tender documents
and bills of quantities (they sit on national portals) and from terrain classes; both are wired, the second fills on
the server.

**First flags on real data:** F01 69 (above the 90th percentile, 15+ comparables), F02 4 buyers repeatedly above the
75th percentile, F03 73 (same item, same year, a neighbouring buyer paid half or less).
Every case shows the comparison set ("N similar contracts, median X, this one Y"), the words the quantity was read
from, and the model's confidence. Fewer than 15 comparables = information only, never a flag.
