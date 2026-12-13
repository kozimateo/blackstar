"""Ghost Projects: G01 paid, nothing built; G02 completed before visible; G03 double funding; G04 impossible location;
V01/V02 (M5 Lights Check). G01/G02/V* read the satellite results stored by `cli ghost-check`."""
import re
from collections import defaultdict
from datetime import date

from core.models import ProjectSite
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register
from engines.sat.ghost import is_works, visible


def _ids(cl, p):
    return [x for x in (cl.get(p.beneficiary_id) if p.beneficiary_id else None,) if x]


@register
class G01PaidNothingBuilt(Detector):
    id, family, version = "G01", "G", "1.0"
    record_types = {"project_site"}
    description = "Project paid for, but satellite images show no change at the site"
    innocent_reasons = ["The published point may not be the exact site", "Works may be underground or indoors (pipes, refurbishment)",
                        "Small works below what a 20 m pixel can show"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        for p in session.query(ProjectSite).filter(ProjectSite.sat.isnot(None)):
            s = p.sat or {}
            if "now" not in s or visible(s["now"]) or not is_works(p.name):
                continue
            big = (p.funded_amount or 0) >= 5_000_000
            yield {"fingerprint": fingerprint(p.id), "entity_ids": _ids(cl, p), "refs": {"project": p.id},
                   "strength": 0.9 if big else 0.75 if (p.funded_amount or 0) >= 1_000_000 else 0.6, "value_eur": p.funded_amount,
                   "event_date": p.end_date, "metrics": {"category": p.category_label, "before": s.get("before_dates"),
                                                         "now": s.get("now_dates"), "delta": s["now"].get("_delta")},
                   "evidence_doc_ids": [p.source_doc_id] if p.source_doc_id else [],
                   "summary": f"€{(p.funded_amount or 0):,.0f} project '{(p.name or '')[:80]}': no visible change at the published site since before it started"}


@register
class G02CompletedBeforeVisible(Detector):
    id, family, version = "G02", "G", "1.0"
    record_types = {"project_site"}
    description = "Claimed completion date comes before any change is visible"
    innocent_reasons = ["The completion date may be administrative (financial closure)", "Cloud cover around the completion date"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        for p in session.query(ProjectSite).filter(ProjectSite.sat.isnot(None)):
            s = p.sat or {}
            if "at_end" in s and "now" in s and is_works(p.name) and not visible(s["at_end"]) and visible(s["now"]):
                yield {"fingerprint": fingerprint(p.id), "entity_ids": _ids(cl, p), "refs": {"project": p.id}, "strength": 0.6,
                       "value_eur": p.funded_amount, "event_date": p.end_date,
                       "metrics": {"claimed_end": str(p.end_date), "at_end": s.get("at_end_dates"), "now": s.get("now_dates")},
                       "summary": f"Declared finished on {p.end_date}, but the change at the site only appears later"}


def _tokens(t):
    return {w for w in re.findall(r"\w{4,}", (t or "").lower())}


@register
class G03DoubleFunding(Detector):
    id, family, version = "G03", "G", "1.0"
    record_types = {"project_site"}
    description = "Same site and very similar project funded by two programmes or funds"
    innocent_reasons = ["Large projects are split into phases with separate funding", "Co-financing from two funds is allowed when declared"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        grid = defaultdict(list)
        for p in session.query(ProjectSite).filter(ProjectSite.shared_point <= 3, ProjectSite.lat.isnot(None)):
            grid[(round(p.lat, 3), round(p.lon, 3))].append(p)  # ~100 m cells
        for cell, ps in grid.items():
            for i, a in enumerate(ps):
                for b in ps[i + 1:]:
                    if a.programme == b.programme and a.fund == b.fund:
                        continue
                    ta, tb = _tokens(a.name), _tokens(b.name)
                    sim = len(ta & tb) / max(1, len(ta | tb))
                    if sim >= 0.6 and abs((a.lat - b.lat)) < 0.0005 and abs(a.lon - b.lon) < 0.0006:
                        yield {"fingerprint": fingerprint(min(a.id, b.id), max(a.id, b.id)), "entity_ids": sorted(set(_ids(cl, a) + _ids(cl, b))),
                               "refs": {"projects": [a.id, b.id]}, "strength": 0.7, "value_eur": min(a.funded_amount or 0, b.funded_amount or 0),
                               "metrics": {"title_similarity": round(sim, 2), "programmes": [a.programme, b.programme], "funds": [a.fund, b.fund]},
                               "summary": f"Two fundings for the same site and near-identical title ({a.programme} / {b.programme})"}


@register
class G04ImpossibleLocation(Detector):
    id, family, version = "G04", "G", "1.0"
    record_types = {"project_site"}
    description = "Project located in the sea or outside the region it was funded for"
    innocent_reasons = ["Coordinates entered with a typo", "Region-wide projects get a placeholder point"]

    def run(self, session, ctx):
        from engines.sat.regions import region_check
        cl = frame(session, ctx)["cluster"]
        for p in session.query(ProjectSite).filter(ProjectSite.lat.isnot(None), ProjectSite.nuts2.isnot(None)):
            r = region_check(p.lon, p.lat, p.nuts2)
            if r and r["problem"]:
                yield {"fingerprint": fingerprint(p.id), "entity_ids": _ids(cl, p), "refs": {"project": p.id},
                       "strength": 0.4, "value_eur": p.funded_amount, "metrics": r,
                       "summary": f"Project point is {r['problem']} (funded under {p.nuts2})"}


@register
class V01NoNewLight(Detector):
    id, family, version = "V01", "V", "1.0"
    record_types = {"project_site"}
    description = "Electrification/lighting/industrial project with no rise in night-time light"
    innocent_reasons = ["~500 m pixels: small projects don't show", "LED replacement can reduce measured light"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        for p in session.query(ProjectSite).filter(ProjectSite.sat.isnot(None)):
            lc = (p.sat or {}).get("lights")
            if lc and lc.get("net_rise") is not None and not lc["significant"]:
                yield {"fingerprint": fingerprint(p.id), "entity_ids": _ids(cl, p), "refs": {"project": p.id}, "strength": 0.4,
                       "value_eur": p.funded_amount, "metrics": lc,
                       "summary": "No significant rise in night-time light after the project, compared with the surrounding area"}


__all__ = ["date"]
