"""Subsidies S01-S07 (spec section 5). Parcel data is anonymous in the open maps (NL, FR), so S01 can flag a parcel
without naming anyone; S02-S07 run where claims link beneficiaries to parcels or amounts (lawfully published data)."""
import math
from collections import defaultdict

from core.models import Entity, Parcel, SubsidyClaim
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register

WORLDCOVER = {10: "trees", 20: "shrubland", 30: "grassland", 40: "cropland", 50: "built-up", 60: "bare", 80: "water", 90: "wetland"}


@register
class S01LandNotAsClaimed(Detector):
    id, family, version = "S01", "S", "1.0"
    record_types = {"parcel"}
    description = "Land declared as permanent grassland shows no vegetation in any season"
    innocent_reasons = ["Severe drought year", "Parcel boundary drawn wider than the field", "Freshly reseeded meadow"]

    def run(self, session, ctx):
        for p in session.query(Parcel).filter(Parcel.use_class == "permanent_grassland", Parcel.sat.isnot(None)):
            s = p.sat or {}
            vals = [v for v in s.get("ndvi_by_season") or [] if v is not None]
            if len(vals) < 3 or max(vals) >= 0.2:
                continue
            wc = s.get("worldcover")
            strength = 0.9 if wc in (50, 60) else 0.75 if (p.area_ha or 0) >= 1 else 0.6
            if s.get("drought"):
                strength -= 0.2
            yield {"fingerprint": fingerprint(p.id, s.get("year")), "entity_ids": [], "refs": {"parcel": p.id}, "strength": round(strength, 2),
                   "metrics": {"claimed": p.claimed_use, "year": s.get("year"), "ndvi_by_season": s.get("ndvi_by_season"),
                               "worldcover": WORLDCOVER.get(wc, wc), "area_ha": p.area_ha, "lat": round(p.lat, 5), "lon": round(p.lon, 5)},
                   "summary": f"{p.area_ha} ha declared '{p.claimed_use}' ({s.get('year')}): highest NDVI all year {max(vals):.2f}"
                              f"{'; map says ' + WORLDCOVER.get(wc, str(wc)) if wc else ''}"}


@register
class S02SameParcelTwice(Detector):
    id, family, version = "S02", "S", "1.0"
    record_types = {"subsidy_claim", "parcel"}
    description = "Parcels of different beneficiaries overlap by more than 20%"
    innocent_reasons = ["Land sold or rented during the year", "Digitising errors in the parcel map"]

    def run(self, session, ctx):
        from shapely import wkt
        from shapely.strtree import STRtree
        cl = frame(session, ctx)["cluster"]
        owner = {}
        for c in session.query(SubsidyClaim).filter(SubsidyClaim.parcel_ids.isnot(None), SubsidyClaim.beneficiary_id.isnot(None)):
            for pid in c.parcel_ids or []:
                owner.setdefault((pid, c.year), set()).add(cl.get(c.beneficiary_id))
        ps = [p for p in session.query(Parcel).filter(Parcel.geom_wkt.isnot(None)) if any((p.id, y) in owner for y in {k[1] for k in owner})]
        geoms = [wkt.loads(p.geom_wkt) for p in ps]
        if not geoms:
            return
        tree = STRtree(geoms)
        for i, p in enumerate(ps):
            for j in tree.query(geoms[i], predicate="intersects"):
                if j <= i:
                    continue
                q = ps[j]
                for (pid, y), who in owner.items():
                    if pid != p.id:
                        continue
                    other = owner.get((q.id, y), set())
                    if other and not (who & other):
                        ov = geoms[i].intersection(geoms[j]).area / min(geoms[i].area, geoms[j].area)
                        if ov > 0.2:
                            yield {"fingerprint": fingerprint(p.id, q.id, y), "entity_ids": sorted(who | other), "refs": {"parcels": [p.id, q.id]},
                                   "strength": 0.8, "metrics": {"overlap": round(ov, 2), "year": y},
                                   "summary": f"Two beneficiaries claimed overlapping land in {y} ({int(ov * 100)}% overlap)"}


@register
class S03DistantClaimant(Detector):
    id, family, version = "S03", "S", "1.0"
    record_types = {"subsidy_claim"}
    description = "Beneficiary registered far from the claimed land (municipality level only)"
    innocent_reasons = ["Owners often live in cities and farm through contractors"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        for c in session.query(SubsidyClaim).filter(SubsidyClaim.parcel_ids.isnot(None), SubsidyClaim.beneficiary_id.isnot(None)):
            e = session.get(Entity, c.beneficiary_id)
            a = e.attrs or {}
            if a.get("lat") is None:
                continue
            p = session.get(Parcel, (c.parcel_ids or [None])[0])
            if not p or p.lat is None:
                continue
            km = _km(a["lat"], a["lon"], p.lat, p.lon)
            if km > 200:
                yield {"fingerprint": fingerprint(c.id), "entity_ids": [cl.get(c.beneficiary_id)], "refs": {"claim": c.id}, "strength": 0.3,
                       "value_eur": c.amount, "metrics": {"km": round(km)}, "summary": f"Beneficiary's municipality is {km:.0f} km from the claimed land"}


@register
class S04RegionalSpike(Detector):
    id, family, version = "S04", "S", "1.0"
    record_types = {"subsidy_claim"}
    description = "Claims in a region up more than 50% year on year"
    innocent_reasons = ["New scheme or payment backlog paid in one year"]

    def run(self, session, ctx):
        tot = defaultdict(float)
        for c in session.query(SubsidyClaim).filter(SubsidyClaim.region.isnot(None), SubsidyClaim.year.isnot(None)):
            tot[(c.country, c.region, c.year)] += c.amount or 0
        for (cc, reg, y), v in tot.items():
            prev = tot.get((cc, reg, y - 1))
            if prev and prev > 100_000 and v > 1.5 * prev:
                yield {"fingerprint": fingerprint(cc, reg, y), "entity_ids": [], "strength": 0.5, "value_eur": v - prev,
                       "metrics": {"region": reg, "year": y, "total": round(v), "previous": round(prev), "growth": round(v / prev - 1, 2)},
                       "summary": f"Subsidy claims in {reg} rose {int((v / prev - 1) * 100)}% in {y}"}


@register
class S05SharedAccount(Detector):
    id, family, version = "S05", "S", "1.0"
    record_types = {"subsidy_claim"}
    description = "Many beneficiaries share one bank account or address (only where lawfully public, e.g. court files)"
    innocent_reasons = ["Cooperatives and family farms legitimately share addresses"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        by = defaultdict(set)
        for c in session.query(SubsidyClaim).filter(SubsidyClaim.beneficiary_id.isnot(None)):
            e = session.get(Entity, c.beneficiary_id)
            k = (e.attrs or {}).get("court_file_shared_account")  # set only by loaders of public court records
            if k:
                by[k].add(cl.get(c.beneficiary_id))
        for k, who in by.items():
            if len(who) >= 5:
                yield {"fingerprint": fingerprint(k), "entity_ids": sorted(who), "strength": 0.8, "metrics": {"beneficiaries": len(who)},
                       "summary": f"{len(who)} beneficiaries share one account in public court records"}


@register
class S06ImpossibleLivestock(Detector):
    id, family, version = "S06", "S", "1.0"
    record_types = {"subsidy_claim"}
    description = "Animals per hectare far above the regional norm"
    innocent_reasons = ["Intensive units (pigs, poultry) need little land", "Animals kept on rented common pasture"]
    NORM = 2.0  # grazing livestock units per ha (Eurostat typical upper range); overridable via detector config

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        for c in session.query(SubsidyClaim).filter(SubsidyClaim.animals.isnot(None), SubsidyClaim.parcel_ids.isnot(None)):
            ha = sum((session.get(Parcel, i).area_ha or 0) for i in c.parcel_ids or [] if session.get(Parcel, i))
            if ha > 0 and c.animals / ha > 3 * self.NORM:
                yield {"fingerprint": fingerprint(c.id), "entity_ids": [cl.get(c.beneficiary_id)] if c.beneficiary_id else [],
                       "refs": {"claim": c.id}, "strength": 0.7 if c.animals / ha > 6 * self.NORM else 0.5, "value_eur": c.amount,
                       "metrics": {"animals": c.animals, "ha": round(ha, 2), "per_ha": round(c.animals / ha, 1)},
                       "summary": f"{c.animals:.0f} animals on {ha:.1f} ha ({c.animals / ha:.1f}/ha)"}


@register
class S07PoliticianLinked(Detector):
    id, family, version = "S07", "S", "1.0"
    record_types = {"subsidy_claim"}
    description = "Beneficiary is linked to a politically exposed person (≥2-attribute match)"
    innocent_reasons = ["Politicians may farm; what matters is whether rules were followed"]

    def run(self, session, ctx):
        from core.models import Position, Relation
        cl = frame(session, ctx)["cluster"]
        pep = {cl.get(p.person_id) for p in session.query(Position)}
        links = defaultdict(set)
        for r in session.query(Relation).filter(Relation.type.in_(("officer_of", "owner_of", "declared_relative_of"))):
            links[cl.get(r.dst_id)].add(cl.get(r.src_id))
        for c in session.query(SubsidyClaim).filter(SubsidyClaim.beneficiary_id.isnot(None)):
            b = cl.get(c.beneficiary_id)
            who = (({b} & pep) | (links.get(b, set()) & pep))
            if who:
                yield {"fingerprint": fingerprint(c.id), "entity_ids": [b] + sorted(who - {b}), "refs": {"claim": c.id}, "strength": 0.5,
                       "value_eur": c.amount, "metrics": {"year": c.year, "scheme": c.scheme},
                       "summary": f"Subsidy {c.year} to a beneficiary that is, or is linked to, a person in public office"}


def _km(a, b, c, d):
    r = 6371.0
    p1, p2 = math.radians(a), math.radians(c)
    dl = math.radians(d - b)
    return r * math.acos(max(-1, min(1, math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(dl))))
