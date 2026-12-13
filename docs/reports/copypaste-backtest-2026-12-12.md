# Copy-Paste Consultants (M2): backtest and first real reports, 12 Dec 2026

**Real reports.** Four studies commissioned by the European Commission (Publications Office PDFs: energy permit-granting
study, age-assurance and fundamental-rights analysis, an ex-post evaluation summary, an innovation report) were read,
fingerprinted and checked against each other and Wikipedia. None showed copied text (0%) — expected for studies of
this kind, and a useful check that the method doesn't invent matches. In the first attempt Wikipedia rate-limited the
sandbox; the checker now honours Retry-After and records failed requests, so a blocked check shows as
"check incomplete" instead of a false "0% copied".

**End-to-end planted test.** Real study text with real Wikipedia paragraphs planted at known shares. The checker had to
find the source itself (exact-phrase searches of 8-word probes spread through the report, then reading the articles it
hit) and measure the share. 7 of 8 planned runs completed before the sandbox restarted.

| Base report | Planted | Measured | Planted from | Source found | Wikipedia requests ok / failed |
|---|---|---|---|---|---|
| Study on national permit granting process app… | 0.0% | 0.0% | Electric power transmission | – | 12 / 0 |
| Study on national permit granting process app… | 30.5% | 30.5% | Innovation | yes | 15 / 0 |
| Study on national permit granting process app… | 32.6% | 33.4% | Age verification system | yes | 19 / 0 |
| Study on national permit granting process app… | 53.4% | 53.4% | Environmental impact assessment | yes | 14 / 0 |
| Analysis of the impact of age assurance on fu… | 0.0% | 0.0% | Fundamental rights | – | 13 / 0 |
| Analysis of the impact of age assurance on fu… | 30.9% | 30.9% | Electric power transmission | yes | 17 / 1 |
| Analysis of the impact of age assurance on fu… | 46.8% | 46.9% | Innovation | yes | 19 / 0 |

Mean absolute error 0.1 percentage points. K01 (copied > 30%): 5 true positives,
0 false positives, 0 misses, 2 true negatives.
Where an article redirects (e.g. "Age verification system" → "Age verification") the source is found under its new
title. Small overlaps with neighbouring articles (shared definitions) add under one point.

**€ per original page** needs the contract value: reports added from contracts carry it (CLI `report-add --value`,
or the contract link); K03 compares with the sector median once a sector has ten reports.
The AI-writing signal (K04) is weak by design and never raises a case alone.
