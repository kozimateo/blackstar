"""Permit Gap PG01: a new structure (new footprint) with no new-building permit on the same building id or within
50 m in the 6 years before it appeared. Pilot cities only (those that publish both)."""
import math
from collections import defaultdict
from datetime import timedelta

from core.models import Footprint, Permit
from detectors.base import Detector, fingerprint, register


def _cell(lat, lon):
    return (round(lat / 0.0005), round(lon / 0.0005))   # ~50 m cells


def _m(a, b, c, d):
    return math.hypot((a - c) * 111_320, (b - d) * 111_320 * math.cos(math.radians(a)))


@register
class PG01NoPermit(Detector):
    id, family, version = "PG01", "PG", "1.0"
    record_types = {"footprint", "permit"}
    description = "New building with no building permit found within 50 m"
    innocent_reasons = ["Permit filed under a different address or lot", "Footprint is an extension of an older building",
                        "Accessory structures (sheds, garages) may not need a new-building permit"]

    def run(self, session, ctx):
        by_bin, grid = set(), defaultdict(list)
        cities = set()
        for p in session.query(Permit):
            cities.add(p.city)
            if p.url and p.url.startswith("bin:"):
                by_bin.add(p.url[4:])
            if p.lat is not None:
                cy, cx = _cell(p.lat, p.lon)
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        grid[(cy + dy, cx + dx)].append(p)
        for f in session.query(Footprint).filter(Footprint.city.in_(cities)):
            b = (f.source or "").split("bin:")[-1] if "bin:" in (f.source or "") else None
            if b and b in by_bin:
                continue
            near = [p for p in grid.get(_cell(f.lat, f.lon), []) if _m(f.lat, f.lon, p.lat, p.lon) <= 50
                    and (p.issued is None or f.first_seen is None or p.issued >= f.first_seen - timedelta(days=6 * 365))]
            if near or (f.area_m2 or 0) < 40:
                continue
            yield {"fingerprint": fingerprint(f.id), "entity_ids": [], "refs": {"footprint": f.id}, "strength": 0.5 if (f.area_m2 or 0) >= 150 else 0.35,
                   "event_date": f.first_seen, "metrics": {"city": f.city, "built": str(f.first_seen)[:4], "area_m2": f.area_m2,
                                                           "lat": round(f.lat, 6), "lon": round(f.lon, 6)},
                   "summary": f"New {f.area_m2:.0f} m² building ({str(f.first_seen)[:4]}) with no new-building permit within 50 m"}
