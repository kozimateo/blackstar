"""Permit Gap pilot: New York City (open data, Socrata): new-building permits/filings and building footprints with
their construction year. Only the location, date and type of each permit are stored; no names of owners or applicants."""
from datetime import date, datetime

from core.models import Footprint, Permit
from ingest.http import client, get

NYC = "https://data.cityofnewyork.us/resource"
BIS_PERMITS = "ipu4-2q9a"       # DOB permit issuance (BIS), job_type NB
NOW_FILINGS = "w9ak-ipjd"       # DOB NOW job filings, job_type New Building
FOOTPRINTS = "5zhs-2jue"        # building footprints with construction_year


def _d(s):
    if not s:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:26], fmt).date()
        except ValueError:
            continue
    return None


def _pages(c, ds, where, select=None, page=5000, max_rows=100_000):
    off = 0
    while off < max_rows:
        params = {"$where": where, "$limit": page, "$offset": off, "$order": ":id"}
        if select:
            params["$select"] = select
        rows = get(c, f"{NYC}/{ds}.json", params=params).json()
        yield from rows
        if len(rows) < page:
            break
        off += page


def load_nyc(session, since_year=2016, footprints_from=2021, transport=None):
    n_p = n_f = 0
    with client(transport, timeout=120) as c:
        for r in _pages(c, BIS_PERMITS, f"job_type='NB' AND gis_latitude IS NOT NULL AND issuance_date >= '01/01/{since_year}'",
                        select="job__,bin__,issuance_date,gis_latitude,gis_longitude,house__,street_name,borough"):
            key = f"nyc-bis:{r.get('job__')}:{r.get('bin__')}"
            if session.query(Permit.id).filter_by(source_key=key).first():
                continue
            session.add(Permit(source_key=key, city="nyc", kind="new_building", issued=_d(r.get("issuance_date")),
                               lat=float(r["gis_latitude"]), lon=float(r["gis_longitude"]),
                               address=f"{r.get('house__', '')} {r.get('street_name', '')}, {r.get('borough', '')}".strip(),
                               url=f"bin:{r.get('bin__')}"))
            n_p += 1
        for r in _pages(c, NOW_FILINGS, f"job_type='New Building' AND latitude IS NOT NULL AND filing_date >= '{since_year}-01-01'",
                        select="job_filing_number,bin,filing_date,approved_date,latitude,longitude,house_no,street_name,borough"):
            key = f"nyc-now:{r.get('job_filing_number')}"
            if session.query(Permit.id).filter_by(source_key=key).first():
                continue
            session.add(Permit(source_key=key, city="nyc", kind="new_building_filing",
                               issued=_d(r.get("approved_date")) or _d(r.get("filing_date")),
                               lat=float(r["latitude"]), lon=float(r["longitude"]),
                               address=f"{r.get('house_no', '')} {r.get('street_name', '')}, {r.get('borough', '')}".strip(),
                               url=f"bin:{r.get('bin')}"))
            n_p += 1
        session.flush()
        for r in _pages(c, FOOTPRINTS, f"construction_year >= {footprints_from} AND last_status_type = 'Constructed'",
                        select="bin,doitt_id,construction_year,shape_area,the_geom"):
            key = f"nyc-fp:{r.get('doitt_id')}"
            if session.query(Footprint.id).filter_by(source_key=key).first():
                continue
            from shapely.geometry import shape
            g = shape(r["the_geom"])
            ct = g.centroid
            session.add(Footprint(source_key=key, city="nyc", source=f"nyc_footprints bin:{r.get('bin')}",
                                  first_seen=date(int(r["construction_year"]), 1, 1), lat=ct.y, lon=ct.x,
                                  area_m2=round(float(r.get("shape_area") or 0) * 0.092903, 1), geom_wkt=g.wkt))
            n_f += 1
        session.flush()
    return {"permits": n_p, "footprints": n_f}
