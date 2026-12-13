"""W2 Claim vs Plume flags (companies only). CP01 repeated large leaks at a company claiming net zero / low emissions;
CP02 emissions rising while a reduction is claimed; CP03 green money with no measurable drop at the funded sites."""
from core.models import ClimateClaim, ProjectSite
from detectors.base import Detector, fingerprint, register
from engines import plumes as pl

INNOCENT = ["Plume attribution to an operator uses map data within 800 m and can be wrong",
            "A single plume is a snapshot (kg/h at one moment), not an annual total", "Targets can cover a different scope or base year",
            "Emissions can rise with output while intensity falls"]


@register
class CP01LeaksVsClaim(Detector):
    id, family, version = "CP01", "CP", "1.0"
    record_types = {"plume", "climate_claim"}
    description = "Repeated large methane/CO2 plumes at a company claiming net zero or low emissions"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for r in pl.leaks_vs_claims(session):
            yield {"fingerprint": fingerprint(r["operator"], r["company"]), "entity_ids": [], "refs": {"plumes": r["plume_ids"]},
                   "strength": 0.45 if r["days"] < 4 else 0.55, "metrics": r,
                   "summary": f"{r['plumes']} plumes on {r['days']} days (mean {r['mean_kg_h']:,} kg/h) at a site operated by {r['operator']}; "
                              f"{r['company']} has a {r['claims'][0]['kind'].replace('_', ' ')} claim ({r['claims'][0]['status']})"}


@register
class CP02RisingVsReduction(Detector):
    id, family, version = "CP02", "CP", "1.0"
    record_types = {"emission_record", "climate_claim"}
    description = "Verified emissions rising while a reduction target is claimed"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for t in pl.emission_trends(session):
            if t["per_year"] < 0.05:
                continue
            comp = pl.match_company(session, t["operator"])
            if not comp:
                continue
            cl = session.query(ClimateClaim).filter(ClimateClaim.company_norm == comp, ClimateClaim.kind.in_(("near_term_reduction", "reduction", "net_zero"))).first()
            if not cl:
                continue
            yield {"fingerprint": fingerprint(t["operator"], t["to"]), "entity_ids": [], "refs": {"operator": t["operator"]}, "strength": 0.4,
                   "metrics": {**t, "claim": cl.quote[:300] if cl.quote else None, "claim_source": cl.source},
                   "summary": f"{t['operator']}: verified emissions {t['t_from']:,.0f} t ({t['from']}) → {t['t_to']:,.0f} t ({t['to']}), "
                              f"+{t['per_year']:.0%}/year, while {cl.company} claims a reduction"}


@register
class CP03GreenMoneyNoDrop(Detector):
    id, family, version = "CP03", "CP", "1.0"
    record_types = {"emission_record", "project_site"}
    description = "Green subsidy at an installation's operator with no emissions drop after the project"
    innocent_reasons = INNOCENT + ["The funded project may target another site of the same company"]

    def run(self, session, ctx):
        trends = {t["operator"]: t for t in pl.emission_trends(session, years=4)}
        if not trends:
            return
        from rapidfuzz import fuzz, process
        ops = list(trends)
        green = session.query(ProjectSite).filter(ProjectSite.category.in_(("038", "039", "040", "041", "042", "047", "048", "049")))
        for ps in green:
            if not ps.end_date or not ps.name:
                continue
            ben = ps.name
            best = process.extractOne(pl._norm(ben), [pl._norm(o) for o in ops], scorer=fuzz.token_set_ratio)
            if not best or best[1] < 92:
                continue
            t = trends[ops[best[2]]]
            if t["from"] <= ps.end_date.year and t["per_year"] >= 0:
                yield {"fingerprint": fingerprint(ps.id, t["operator"]), "entity_ids": [ps.beneficiary_id], "refs": {"site": ps.id}, "strength": 0.35,
                       "value_eur": ps.funded_amount, "metrics": {**t, "project": ps.name[:200], "project_end": str(ps.end_date)},
                       "summary": f"Green project “{ps.name[:80]}” ended {ps.end_date:%Y}; operator's verified emissions did not fall ({t['per_year']:+.0%}/year)"}
