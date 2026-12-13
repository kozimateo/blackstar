"""W4 Ground Watch: GW01 faster than the surroundings, GW02 sinking speeding up, GW03 one part moving against another,
GW04 movement but no maintenance contract. Wording: "measured movement; needs engineering inspection"."""
from datetime import timedelta

from core.models import GroundPoint, Tender
from detectors.base import Detector, fingerprint, register

NOTE = "Measured ground movement; needs engineering inspection. This is not a finding that the structure is unsafe."


def _extra():
    from ingest.egms import extra
    return extra()


@register
class GW01FasterThanSurroundings(Detector):
    id, family, version = "GW01", "GW", "1.0"
    record_types = {"ground_point"}
    description = "Structure moving > 5 mm/yr faster than the ground around it"
    innocent_reasons = ["Seasonal or thermal movement of the structure", "Recent fill or settlement of new works"]

    def run(self, session, ctx):
        ex = _extra()
        for g in session.query(GroundPoint):
            bg = (ex.get(g.asset_key) or {}).get("background")
            if bg is None or g.velocity_mm_yr is None:
                continue
            diff = g.velocity_mm_yr - bg
            if abs(diff) > 5:
                yield {"fingerprint": fingerprint(g.asset_key), "entity_ids": [], "refs": {"asset": g.asset_key}, "strength": 0.6 if abs(diff) > 10 else 0.45,
                       "metrics": {"asset": g.asset_name, "kind": g.asset_kind, "velocity": g.velocity_mm_yr, "background": bg, "points": g.n_points,
                                   "lat": g.lat, "lon": g.lon, "note": NOTE},
                       "summary": f"{g.asset_kind} '{g.asset_name}': {g.velocity_mm_yr:+.1f} mm/yr vs {bg:+.1f} around it. {NOTE}"}


@register
class GW02Accelerating(Detector):
    id, family, version = "GW02", "GW", "1.0"
    record_types = {"ground_point"}
    description = "Sinking is speeding up"
    innocent_reasons = ["Drought years lower groundwater and speed up subsidence regionally"]

    def run(self, session, ctx):
        for g in session.query(GroundPoint).filter(GroundPoint.accel.isnot(None)):
            if g.accel <= -3 and (g.velocity_mm_yr or 0) < -2:
                yield {"fingerprint": fingerprint(g.asset_key), "entity_ids": [], "refs": {"asset": g.asset_key}, "strength": 0.6,
                       "metrics": {"asset": g.asset_name, "velocity": g.velocity_mm_yr, "accel": g.accel, "note": NOTE},
                       "summary": f"{g.asset_kind} '{g.asset_name}' is sinking faster lately ({g.accel:+.1f} mm/yr change). {NOTE}"}


@register
class GW03DifferentialMovement(Detector):
    id, family, version = "GW03", "GW", "1.0"
    record_types = {"ground_point"}
    description = "One part of a bridge or dam moving against another"
    innocent_reasons = ["Expansion joints and thermal movement", "Noise in radar points on steel structures"]

    def run(self, session, ctx):
        ex = _extra()
        for g in session.query(GroundPoint).filter(GroundPoint.asset_kind.in_(("bridge", "dam", "tunnel"))):
            e = ex.get(g.asset_key) or {}
            if g.n_points >= 6 and (e.get("p90", 0) - e.get("p10", 0)) > 6:
                yield {"fingerprint": fingerprint(g.asset_key), "entity_ids": [], "refs": {"asset": g.asset_key}, "strength": 0.7,
                       "metrics": {"asset": g.asset_name, "p10": e.get("p10"), "p90": e.get("p90"), "points": g.n_points, "note": NOTE},
                       "summary": f"Parts of {g.asset_kind} '{g.asset_name}' move differently ({e.get('p10')} to {e.get('p90')} mm/yr). {NOTE}"}


@register
class GW04NoMaintenance(Detector):
    id, family, version = "GW04", "GW", "1.0"
    record_types = {"ground_point", "tender"}
    description = "Moving structure with no maintenance or inspection tender naming it"
    innocent_reasons = ["Maintenance may be in framework contracts that don't name each structure"]

    def run(self, session, ctx):
        flagged = {g for g in session.query(GroundPoint) if (g.velocity_mm_yr or 0) < -5}
        if not flagged:
            return
        titles = [(t.title or "").lower() for t in session.query(Tender).filter(Tender.title.isnot(None))]
        for g in flagged:
            name = (g.asset_name or "").lower()
            if len(name) >= 5 and not any(name in t for t in titles):
                yield {"fingerprint": fingerprint(g.asset_key), "entity_ids": [], "refs": {"asset": g.asset_key}, "strength": 0.35,
                       "metrics": {"asset": g.asset_name, "velocity": g.velocity_mm_yr, "note": NOTE},
                       "summary": f"{g.asset_kind} '{g.asset_name}' moves {g.velocity_mm_yr:+.1f} mm/yr; no tender names it. {NOTE}"}


__all__ = ["timedelta"]
