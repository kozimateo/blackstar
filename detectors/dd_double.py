"""W8 Double Dip flags. DD01 the same site and scope funded by two or more donors in overlapping years; DD02 the same
implementer reporting the same results to several donors; DD03 total funding far above the Fair Price estimate."""
from collections import defaultdict

from core.models import AidProject
from detectors.base import Detector, fingerprint, register
from engines import doubledip as dd

INNOCENT = ["Co-financing: several donors openly fund parts of one programme", "Pass-through: donor A funds donor B's programme and both report it",
            "Similar wording for different phases or regions of a programme"]


def _countries(session):
    return [c for (c,) in session.query(AidProject.country).distinct() if c]


@register
class DD01SameSiteTwoDonors(Detector):
    id, family, version = "DD01", "DD", "1.0"
    record_types = {"aid_project"}
    description = "The same site and scope funded by two or more donors in overlapping years"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for c in _countries(session):
            for r in dd.candidates(session, c, min_sim=0.6):
                if not r["same_place"]:
                    continue
                yield {"fingerprint": fingerprint(min(r["a"], r["b"]), max(r["a"], r["b"]), "DD01"), "entity_ids": [],
                       "refs": {"aid_project": [r["a"], r["b"]]}, "strength": 0.15 if r["passthrough"] else 0.4,
                       "value_eur": sum(x for x in r["amounts_eur"] if x) or None, "metrics": r,
                       "summary": f"{r['funders'][0]} and {r['funders'][1]} fund similar work in the same place in overlapping years "
                                  f"(text similarity {r['sim']:.2f}{'; likely pass-through' if r['passthrough'] else ''})"}


@register
class DD02SameResultsSeveralDonors(Detector):
    id, family, version = "DD02", "DD", "1.0"
    record_types = {"aid_project"}
    description = "The same implementer reporting the same results to several donors"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for c in _countries(session):
            for r in dd.candidates(session, c, min_sim=0.7):
                if r["same_implementer"] and not r["passthrough"]:
                    yield {"fingerprint": fingerprint(min(r["a"], r["b"]), max(r["a"], r["b"]), "DD02"), "entity_ids": [],
                           "refs": {"aid_project": [r["a"], r["b"]]}, "strength": 0.45, "metrics": r,
                           "summary": f"Same implementer, near-identical project text reported to {r['funders'][0]} and {r['funders'][1]}"}


@register
class DD03AboveFairPrice(Detector):
    id, family, version = "DD03", "DD", "1.0"
    record_types = {"aid_project", "price_obs"}
    description = "Total funding far above the Fair Price estimate"
    innocent_reasons = INNOCENT + ["The project includes much more than the works (equipment, training, studies)"]

    def run(self, session, ctx):
        groups = defaultdict(list)
        for c in _countries(session):
            for r in dd.candidates(session, c, min_sim=0.6):
                if r["same_place"]:
                    groups[min(r["a"], r["b"])].append(max(r["a"], r["b"]))
        for a, bs in groups.items():
            ps = [session.get(AidProject, i) for i in [a] + bs]
            total = sum(p.amount_eur or 0 for p in ps)
            est = dd.fair_total(session, ps[0])
            if not est or total <= 2 * est["fair_p90_total"]:
                continue
            yield {"fingerprint": fingerprint(a, "DD03"), "entity_ids": [], "refs": {"aid_project": [p.id for p in ps]}, "strength": 0.35,
                   "value_eur": total - est["fair_p90_total"], "metrics": {**est, "total_funding_eur": total, "funders": [p.funder for p in ps]},
                   "summary": f"€{total:,.0f} from {len(ps)} funders for {est['quantity']:g} {est['unit']} vs fair 90th percentile €{est['fair_p90_total']:,.0f}"}
