"""W7 Profit Shift Radar flags (companies only). PS01 profit share far above staff share in a low-tax jurisdiction;
PS02 effective tax rate below 5% where profits are big; PS03 large intra-group revenue in a secrecy jurisdiction."""
from detectors.base import Detector, fingerprint, register
from engines import profitshift as ps

INNOCENT = ["Holding, treasury or investment-banking activity needs few staff", "Tax losses carried forward lower the tax for a year",
            "Accrued vs paid tax timing differences", "Gains from one-off sales booked where the asset was held"]


def _yield(d, code, strength, summary):
    return {"fingerprint": fingerprint(d["company"], d["year"], d["jurisdiction"], code), "entity_ids": [d["company_id"]],
            "refs": {"cbcr": [d["company"], d["year"], d["jurisdiction"]]}, "strength": strength, "value_eur": d["profit"],
            "metrics": d, "summary": summary}


@register
class PS01ProfitWithoutStaff(Detector):
    id, family, version = "PS01", "PS", "1.1"
    whole_dataset = True
    record_types = {"cbcr_row"}
    description = "Profit share far above staff share in a low-tax jurisdiction"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for d in ps.analyse(session):
            if d["ps01"]:
                yield _yield(d, "PS01", 0.45, f"{d['company']} {d['year']}: {d['profit_share']:.1%} of group profit in {d['jurisdiction']} "
                                             f"({d['low_tax']}) with {d['staff_share']:.1%} of staff")


@register
class PS02LowEffectiveTax(Detector):
    id, family, version = "PS02", "PS", "1.1"
    whole_dataset = True
    record_types = {"cbcr_row"}
    description = "Effective tax rate below 5% on large profits"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for d in ps.analyse(session):
            if d["ps02"]:
                yield _yield(d, "PS02", 0.4, f"{d['company']} {d['year']}: €{d['profit'] / 1e6:,.0f}M profit in {d['jurisdiction']} taxed at "
                                            f"{d['etr']:.1%} (statutory {d['statutory'] if d['statutory'] is not None else '?'}%)")


@register
class PS03IntraGroupSecrecy(Detector):
    id, family, version = "PS03", "PS", "1.1"
    whole_dataset = True
    record_types = {"cbcr_row"}
    description = "Large intra-group revenue in a secrecy jurisdiction"
    innocent_reasons = INNOCENT + ["Group financing and insurance entities earn mostly intra-group revenue"]

    def run(self, session, ctx):
        for d in ps.analyse(session):
            if d["ps03"]:
                yield _yield(d, "PS03", 0.45, f"{d['company']} {d['year']}: mostly intra-group revenue booked in {d['jurisdiction']}")
