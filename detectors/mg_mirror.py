"""W1 Mirror Gap flags. MG01 mirror gap above the pair/product 95th percentile and above €10M; MG02 CHP (battlefield
items) exports to a transit country ×3 above the 2021 baseline; MG03 unit price far from the product's median."""
from core.models import TradeFlow
from detectors.base import Detector, fingerprint, register
from engines import mirrorgap as mg

INNOCENT = ["Trade statistics lag by months and are revised", "Countries classify goods and partners differently (country of origin vs consignment)",
            "Goods in transit, re-exports and timing differences between export and import months", "Confidential trade suppressed in one country's figures"]


@register
class MG01MirrorGap(Detector):
    id, family, version = "MG01", "MG", "1.1"
    whole_dataset = True
    record_types = {"trade_flow"}
    description = "Exports declared by one country and imports declared by the other don't match"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        years = sorted({p for (p,) in session.query(TradeFlow.period).filter(TradeFlow.freq == "A").distinct()})
        for y in years[-2:]:
            for g in mg.mirror_gaps(session, y):
                if not g["flag"]:
                    continue
                yield {"fingerprint": fingerprint(g["exporter"], g["importer"], g["product"], y), "entity_ids": [], "strength": 0.3,
                       "refs": {"trade": [g["exporter"], g["importer"], g["product"], y]}, "value_eur": round(abs(g["gap"])),
                       "metrics": {**{k: (round(v) if isinstance(v, float) and k != "gap_ratio" else v) for k, v in g.items()}, "year": y,
                                   "gap_ratio": round(g["gap_ratio"], 3)},
                       "summary": f"{g['exporter']}→{g['importer']} HS{g['product']} {y}: exports declared €{g['exports_declared']:,.0f}, "
                                  f"imports declared €{g['imports_declared']:,.0f} (gap €{g['gap']:,.0f})"}


@register
class MG02TransitSpike(Detector):
    id, family, version = "MG02", "MG", "1.1"
    whole_dataset = True
    record_types = {"trade_flow"}
    description = "Battlefield-relevant (CHP) exports to a transit country ×3 above the pre-sanctions baseline"
    innocent_reasons = INNOCENT + ["Real growth of local industry or data centres", "New assembly plants of EU companies"]

    def run(self, session, ctx):
        for r in mg.transit_spikes(session):
            if not r["flag"]:
                continue
            yield {"fingerprint": fingerprint(r["partner"], r["product"]), "entity_ids": [], "strength": 0.45 if r["tier"] in ("1", "2") else 0.35,
                   "refs": {"trade": ["EU", r["partner"], r["product"]]}, "value_eur": r["annual_extra_eur"], "metrics": r,
                   "summary": f"EU exports of {r['label'][:60]} (HS {r['product']}, tier {r['tier']}) to {r['partner_name']}: "
                              f"€{r['recent_month']:,}/month in {r['period']} vs €{r['baseline_2021_month']:,}/month in 2021"}


@register
class MG03UnitPrice(Detector):
    id, family, version = "MG03", "MG", "1.1"
    whole_dataset = True
    record_types = {"trade_flow"}
    description = "Price per kg far from the product's median across partners (mis-invoicing signal)"
    innocent_reasons = INNOCENT + ["Different product mix inside the same HS6 code (e.g. high-end vs bulk chips)"]

    def run(self, session, ctx):
        for r in mg.unit_prices(session):
            if not r["flag"]:
                continue
            yield {"fingerprint": fingerprint(r["partner"], r["product"], r["year"]), "entity_ids": [], "strength": 0.25,
                   "refs": {"trade": ["EU", r["partner"], r["product"], r["year"]]}, "value_eur": r["value_eur"], "metrics": r,
                   "summary": f"EU exports of HS {r['product']} to {r['partner']} in {r['year']}: €{r['eur_per_kg']:,}/kg vs median €{r['median_eur_per_kg']:,}/kg"}
