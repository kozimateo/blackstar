"""W3 Burn-to-Build: BB01 rezoning inside a burn scar within 5 years; BB02 construction inside a burn scar;
BB03 permit cluster for one developer inside burned land; BB04 repeated fires before development.
Wording: "development after fire", never "arson" (unless a court has ruled)."""
import re
from collections import defaultdict
from datetime import timedelta

from core.models import BurnArea, Permit, PublicDecision
from detectors.base import Detector, fingerprint, register

REZONE = re.compile(r"(αποχαρακτηρισ|αναθεώρηση\s+(γ\.?π\.?σ|σχεδίου|ρυμοτομ)|τροποποίηση\s+(ρυμοτομ|σχεδίου πόλεως)|"
                    r"ένταξη\s+στο\s+σχέδιο|επέκταση\s+σχεδίου|χρήσεις\s+γης|ζώνη\s+οικιστικού)", re.I)


@register
class BB01RezoningAfterFire(Detector):
    id, family, version = "BB01", "BB", "1.0"
    record_types = {"burn_area", "public_decision"}
    description = "Land-use or planning decision for the burnt area within 5 years of the fire"
    innocent_reasons = ["Reforestation and protection decisions also mention land use", "Plan revisions cover whole municipalities"]

    def run(self, session, ctx):
        burns = [b for b in session.query(BurnArea).filter(BurnArea.area_ha >= 30, BurnArea.place.isnot(None))]
        if not burns:
            return
        for d in session.query(PublicDecision):
            subj = (d.subject or "")
            if not REZONE.search(subj) or not d.issue_date:
                continue
            for b in burns:
                town = (b.place or "").split(",")[0].replace("Τοπική Κοινότητα", "").replace("Δημοτική Κοινότητα", "").strip()
                if len(town) >= 4 and town in subj and b.fire_date and timedelta(0) <= d.issue_date - b.fire_date <= timedelta(days=5 * 365):
                    yield {"fingerprint": fingerprint(b.id, d.id), "entity_ids": [], "strength": 0.6,
                           "refs": {"burn": b.id, "decision": d.id}, "event_date": d.issue_date,
                           "metrics": {"fire": str(b.fire_date), "decision": str(d.issue_date), "place": b.place},
                           "summary": f"Planning decision naming {town} {(d.issue_date - b.fire_date).days // 30} months after the {b.fire_date.year} fire"}


@register
class BB02ConstructionAfterFire(Detector):
    id, family, version = "BB02", "BB", "1.0"
    record_types = {"burn_area"}
    description = "New buildings or cleared ground inside a burn scar (development after fire)"
    innocent_reasons = ["Rebuilding homes that burned", "Firebreaks and forest roads", "Solar parks on land rezoned before the fire"]

    def run(self, session, ctx):
        for b in session.query(BurnArea).filter(BurnArea.sat.isnot(None)):
            w = (b.sat or {}).get("w3") or {}
            if (w.get("built_ha") or 0) >= 0.5:
                forest = (b.sat or {}).get("forest_share_pct") or 0
                yield {"fingerprint": fingerprint(b.id), "entity_ids": [], "refs": {"burn": b.id},
                       "strength": 0.8 if forest >= 50 else 0.5, "event_date": b.fire_date,
                       "metrics": {"built_ha": w["built_ha"], "checked_ha": w.get("valid_ha"), "forest_before_pct": forest,
                                   "fire": str(b.fire_date), "latest_year": w.get("latest_year"), "regrowth": w.get("regrowth")},
                       "summary": f"{w['built_ha']} ha of new built or cleared ground inside the {b.fire_date.year} burn at {b.place}"
                                  f"{' (forest before the fire)' if forest >= 50 else ''}"}


@register
class BB03PermitCluster(Detector):
    id, family, version = "BB03", "BB", "1.0"
    record_types = {"burn_area", "permit"}
    description = "Cluster of building permits inside burnt land"
    innocent_reasons = ["Permits to rebuild burnt homes"]

    def run(self, session, ctx):
        from shapely import wkt
        from shapely.geometry import Point
        permits = [p for p in session.query(Permit) if p.lat is not None]
        if not permits:
            return
        for b in session.query(BurnArea).filter(BurnArea.geom_wkt.isnot(None)):
            g = wkt.loads(b.geom_wkt)
            inside = [p for p in permits if p.issued and b.fire_date and p.issued > b.fire_date and g.contains(Point(p.lon, p.lat))]
            if len(inside) >= 5:
                yield {"fingerprint": fingerprint(b.id, len(inside) // 5), "entity_ids": [], "refs": {"burn": b.id, "permits": [p.id for p in inside][:50]},
                       "strength": 0.6, "metrics": {"permits": len(inside)}, "summary": f"{len(inside)} building permits inside the {b.fire_date.year} burn"}


@register
class BB04RepeatedFires(Detector):
    id, family, version = "BB04", "BB", "1.0"
    record_types = {"burn_area"}
    description = "The same land burned again within a few years"
    innocent_reasons = ["Fire-prone landscapes burn repeatedly", "Grass regrowth after a fire is highly flammable"]

    def run(self, session, ctx):
        from shapely import wkt
        from shapely.strtree import STRtree
        bs = [b for b in session.query(BurnArea).filter(BurnArea.geom_wkt.isnot(None), BurnArea.fire_date.isnot(None))]
        geoms = [wkt.loads(b.geom_wkt).buffer(0) for b in bs]
        if not geoms:
            return
        tree = STRtree(geoms)
        seen = defaultdict(set)
        for i, b in enumerate(bs):
            for j in tree.query(geoms[i], predicate="intersects"):
                c = bs[j]
                if c.fire_date <= b.fire_date or (c.fire_date - b.fire_date).days > 10 * 365 or (c.fire_date - b.fire_date).days < 60:
                    continue
                ov = geoms[i].intersection(geoms[j]).area / min(geoms[i].area, geoms[j].area)
                if ov >= 0.3 and j not in seen[i]:
                    seen[i].add(j)
                    yield {"fingerprint": fingerprint(b.id, c.id), "entity_ids": [], "refs": {"burns": [b.id, c.id]}, "strength": 0.4,
                           "event_date": c.fire_date, "metrics": {"first": str(b.fire_date), "again": str(c.fire_date), "overlap": round(ov, 2),
                                                                  "place": c.place},
                           "summary": f"Land that burned in {b.fire_date.year} burned again in {c.fire_date.year} ({int(ov * 100)}% overlap) at {c.place}"}
