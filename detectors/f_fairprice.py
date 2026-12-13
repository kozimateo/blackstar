"""M3 Fair Price flags. F01 price above the model's 90th percentile (overpayment in €); F02 the same buyer repeatedly
above the 75th percentile; F03 the same item, same year, bought far cheaper by a neighbouring buyer.
Fewer than 15 comparables = information only (no flag), as the spec requires."""
from collections import defaultdict

from core.models import Entity, PriceObs
from detectors.base import Detector, fingerprint, register
from engines.fairprice import CATS, MIN_COMPARABLES, SUBTYPE

INNOCENT = ["The quantity read from the notice may be wrong or partial (check the quote)",
            "Harder site conditions, extra scope (bridges, drainage, demolition, furniture) or a framework value",
            "Price includes maintenance, warranty or software licences",
            "Urgent or remote delivery"]


def _usable(o):
    return o.p90 and o.unit_price and (o.n_comp or 0) >= MIN_COMPARABLES and o.confidence >= 0.5


def _buyer_ids(session, obs):
    names = {o.buyer_name for o in obs if o.buyer_name and not o.buyer_id}
    if not names:
        return {}
    ents = session.query(Entity.id, Entity.canonical_name).filter(Entity.canonical_name.in_(names), Entity.kind == "public_body").all()
    return {n: i for i, n in ents}


@register
class F01AboveP90(Detector):
    id, family, version = "F01", "F", "1.0"
    record_types = {"price_obs"}
    description = "Unit price above the fair-price model's 90th percentile"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        obs = [o for o in session.query(PriceObs).filter(PriceObs.p90.isnot(None)) if _usable(o) and o.unit_price > o.p90]
        bid = _buyer_ids(session, obs)
        for o in obs:
            ratio = o.unit_price / o.p90
            over_med = (o.unit_price - o.p50) * o.quantity
            over_p90 = (o.unit_price - o.p90) * o.quantity
            unit = CATS[o.category]["unit_label"]
            yield {"fingerprint": fingerprint(o.source_key), "entity_ids": [o.buyer_id or bid.get(o.buyer_name)],
                   "refs": {"price_obs": o.id, "contract": o.contract_id, "source": o.source_key},
                   "strength": 0.4 if ratio < 1.5 else 0.55 if ratio < 2.5 else 0.7, "value_eur": round(over_med),
                   "event_date": o.pub_date,
                   "metrics": {"category": o.category, "subtype": SUBTYPE.get(o.cpv, o.cpv), "quantity": o.quantity, "unit": o.unit,
                               "unit_price": round(o.unit_price, 2), "p50": round(o.p50, 2), "p90": round(o.p90, 2),
                               "n_comparables": o.n_comp, "comparables_median": round(o.comp_median or 0, 2),
                               "over_median_eur": round(over_med), "over_p90_eur": round(over_p90),
                               "quantity_confidence": o.confidence, "quote": o.quote, "model": o.model_version},
                   "baseline": {"p50": round(o.p50, 2), "p90": round(o.p90, 2)},
                   "summary": f"{SUBTYPE.get(o.cpv, o.category)}: {o.unit_price:,.0f} {unit} vs fair median {o.p50:,.0f} "
                              f"(90th pct {o.p90:,.0f}; {o.n_comp} comparables) → about €{over_med:,.0f} above the median"}


@register
class F02RepeatBuyer(Detector):
    id, family, version = "F02", "F", "1.0"
    record_types = {"price_obs"}
    description = "The same buyer repeatedly pays above the 75th percentile"
    innocent_reasons = INNOCENT + ["The buyer works in harder conditions (islands, mountains) than the model knows"]

    def run(self, session, ctx):
        by = defaultdict(list)
        for o in session.query(PriceObs).filter(PriceObs.p75.isnot(None)):
            if _usable(o) and o.buyer_name:
                by[(o.country, o.buyer_name)].append(o)
        for (country, name), os_ in by.items():
            hi = [o for o in os_ if o.unit_price > o.p75]
            if len(os_) < 3 or len(hi) < 3 or len(hi) / len(os_) < 0.6:
                continue
            bid = os_[0].buyer_id or _buyer_ids(session, os_[:1]).get(name)
            yield {"fingerprint": fingerprint(country, name), "entity_ids": [bid], "refs": {"price_obs": [o.id for o in os_]},
                   "strength": 0.45 if len(hi) < 5 else 0.55, "value_eur": round(sum((o.unit_price - o.p50) * o.quantity for o in hi)),
                   "event_date": max(o.pub_date for o in os_ if o.pub_date) if any(o.pub_date for o in os_) else None,
                   "metrics": {"buyer": name, "country": country, "priced": len(os_), "above_p75": len(hi),
                               "categories": sorted({o.category for o in os_})},
                   "summary": f"{name}: {len(hi)} of {len(os_)} priced purchases above the 75th percentile of fair price"}


@register
class F03NeighbourCheaper(Detector):
    id, family, version = "F03", "F", "1.0"
    record_types = {"price_obs"}
    description = "The same item, the same year, bought far cheaper by a neighbouring buyer"
    innocent_reasons = INNOCENT + ["Different specification hidden behind the same CPV code"]

    def run(self, session, ctx):
        groups = defaultdict(list)
        for o in session.query(PriceObs).filter(PriceObs.unit_price.isnot(None), PriceObs.confidence >= 0.5):
            region = (o.nuts or "")[:4] or (o.country or "")
            groups[(o.cpv, o.year, region)].append(o)
        for (cpv, year, region), os_ in groups.items():
            if len(os_) < 2:
                continue
            for o in os_:
                cheaper = [x for x in os_ if x.buyer_name != o.buyer_name and x.unit_price <= 0.5 * o.unit_price
                           and o.quantity / 3 <= x.quantity <= o.quantity * 3]
                if not cheaper:
                    continue
                best = min(cheaper, key=lambda x: x.unit_price)
                yield {"fingerprint": fingerprint(o.source_key), "entity_ids": [o.buyer_id],
                       "refs": {"price_obs": [o.id, best.id]}, "strength": 0.4, "event_date": o.pub_date,
                       "value_eur": round((o.unit_price - best.unit_price) * o.quantity),
                       "metrics": {"subtype": SUBTYPE.get(cpv, cpv), "year": year, "region": region, "unit_price": round(o.unit_price, 2),
                                   "neighbour": best.buyer_name, "neighbour_unit_price": round(best.unit_price, 2),
                                   "quantity": o.quantity, "neighbour_quantity": best.quantity},
                       "summary": f"{o.buyer_name} paid {o.unit_price:,.0f} per {o.unit}; {best.buyer_name} in the same region and "
                                  f"year paid {best.unit_price:,.0f} for a similar quantity"}
