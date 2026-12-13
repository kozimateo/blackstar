# Risk Forecast (M7): walk-forward validation, 12 Dec 2026

**Unit:** public buyer × month (6,354 buyer-months, buyers with ≥ 20 contracts); **target:** share of the buyer's
contracts in the next 90 days that raise a procurement flag (T family). Never a person.
**Features:** past flag rate and count, spending volume and growth, share of direct/negotiated and urgent procedures,
EU cohesion money starting in the next 6 months, elections in the next 6 months (official calendars), new leadership at
the body (Power Map), month. **Model:** gradient-boosted trees (regularised), SHAP explanations.
**Validation:** walk-forward — trained only on months whose 90-day outcome was known before the test quarter, tested
on the next quarter; 8 quarters; only buyer-months with ≥ 3 new contracts are scored.

| | Spearman (ranking accuracy) |
|---|---|
| Model alone | 0.227 |
| Persistence (the buyer's own past flag rate) | 0.411 |
| Chosen blend (model weight 0.0) | 0.411 |

Buyers in the top 10% of the forecast had **1.799×** the average flag rate in the following
90 days.

**Honest reading.** Our flag history is about two years deep (most procurement flags start with the eForms notices of
2024), and with that little history the full model does not yet beat persistence. The job therefore picks the blend
weight by the walk-forward test each month: today it is 0 (pure persistence); the model takes over when it ranks better.
502 buyers forecast (high = top 10%, medium = next 30%); 109 placed on the map at their town.
