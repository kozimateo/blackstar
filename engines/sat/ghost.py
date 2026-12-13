"""Ghost Projects satellite checks (G01 paid-nothing-built, G02 completed-before-visible) and M5 Lights Check.

Per project site (a 300 m square around the published point):
  before  = median of 2 clear passes in the 6 months before the first payment (or the start date)
  at_end  = median of 2 clear passes in the 90 days before the claimed completion date
  now     = median of 2 clear passes in the latest summer-ish window
Results go to ProjectSite.sat; the detectors read them. Sites whose point is an area centroid (many projects at the
same point) are skipped: there is nothing to see at a centroid."""
import logging
from datetime import date, timedelta

from engines import sat

log = logging.getLogger("engines.sat.ghost")
HALF_M = 150
import re  # noqa: E402

# Only physical works can be checked from space. Supplies, equipment, studies, monitoring and grants can't.
WORKS = re.compile(r"(κατασκευ|ανέγερσ|ανεγερσ|ανάπλασ|αναπλασ|διαμόρφωσ|διαμορφωσ|οδοποι|βελτίωσ.*οδ|ασφαλτ|γέφυρ|γεφυρ|"
                   r"φράγμα|φραγμα|δεξαμεν|αποχέτευσ|αποχετευσ|ύδρευσ|υδρευσ|λιμεν|αλιευτικ.*καταφύγ|σχολ.*(κτίρι|συγκρότημ)|"
                   r"νοσοκομ.*(κτίρι|πτέρυγ)|πάρκ|παρκ|construction|building of|new road|bridge|dam\b|harbour|port works)", re.I)
NOT_WORKS = re.compile(r"(προμήθει|προμηθει|εξοπλισμ|μελέτ|μελετ|σχεδί.*διαχείρισ|παρακολούθησ|παρακολουθησ|επιχορήγησ|"
                       r"επιχορηγησ|λογισμικ|ψηφιακ|τηλεμέτρ|σύστημα|συστήματ|συστηματ|κατάρτισ|supply|equipment|study|software|monitoring)", re.I)


def is_works(name):
    return bool(WORKS.search(name or "")) and not NOT_WORKS.search(name or "")


def _composite(lon, lat, start, end, need=2):
    items = sat.scenes(lon, lat, start, end, max_cloud=40)
    got = sat.clear_scenes(None, None, items[::-1], need, min_clear=0.7, lon=lon, lat=lat, half_m=HALF_M)
    if not got:
        return None, []
    return sat.composite([x[2] for x in got]), [str(x[0]["date"]) for x in got]


def check_site(p, today=None):
    today = today or date.today()
    t0 = p.first_payment_date or p.start_date
    if not t0 or t0 < date(2017, 4, 1):  # Sentinel-2 L2A coverage
        return {"skipped": "no start date inside the Sentinel-2 era"}
    before, bd = _composite(p.lon, p.lat, t0 - timedelta(days=180), t0)
    if before is None:
        return {"skipped": "no clear images before the start"}
    now, nd = _composite(p.lon, p.lat, today - timedelta(days=240), today)
    if now is None:
        return {"skipped": "no clear recent images"}
    ch_now = sat.change(before, now)
    res = {"checked": str(today), "before_dates": bd, "now_dates": nd,
           "now": {k: v for k, v in ch_now.items() if k != "_valid_pixels"}}
    if p.end_date and p.end_date < today and p.end_date > t0:
        at_end, ed = _composite(p.lon, p.lat, p.end_date - timedelta(days=90), p.end_date)
        if at_end is not None:
            ch_end = sat.change(before, at_end)
            res["at_end"] = {k: v for k, v in ch_end.items() if k != "_valid_pixels"}
            res["at_end_dates"] = ed
    return res


def visible(ch):
    """Any significant change at the site (new built-up surface or cleared vegetation)."""
    if not ch:
        return False
    d = ch.get("_delta") or {}
    return (ch["built_up"]["pixels"] >= 3 or ch["vegetation_loss"]["pixels"] >= 6
            or abs(d.get("ndbi") or 0) >= 0.04 or abs(d.get("bright") or 0) >= 0.025)


def run(session, limit=50, min_budget=500_000, today=None):
    from core.models import ProjectSite
    today = today or date.today()
    q = (session.query(ProjectSite).filter(ProjectSite.shared_point <= 3, ProjectSite.funded_amount >= min_budget,
                                           ProjectSite.end_date <= today - timedelta(days=180), ProjectSite.sat.is_(None))
         .order_by(ProjectSite.funded_amount.desc()).limit(limit * 5))
    done = 0
    for p in q:
        if not is_works(p.name):
            p.sat = {"skipped": "not physical works (supply, study, equipment or grant)", "checked": str(today)}
            session.flush()
            continue
        try:
            p.sat = check_site(p, today)
        except Exception as e:  # noqa: BLE001
            p.sat = {"error": str(e)[:200], "checked": str(today)}
        session.flush()
        done += 1
    return done


# ---- M5 Lights Check (NASA Black Marble VNP46A3 monthly, EARTHDATA_TOKEN) --------------------------------------------
def light_change(series_site, series_ring, completion, before_months=12, after=(6, 18)):
    """series_*: {date(month): radiance}. Returns site and control-ring change in mean radiance, before vs after."""
    import statistics
    def window(s, a, b):
        return [v for d, v in s.items() if a <= d < b and v is not None]
    pre = (completion - timedelta(days=31 * before_months), completion)
    post = (completion + timedelta(days=31 * after[0]), completion + timedelta(days=31 * after[1]))
    sb, sa = window(series_site, *pre), window(series_site, *post)
    rb, ra = window(series_ring, *pre), window(series_ring, *post)
    if len(sb) < 6 or len(sa) < 6:
        return None
    site = statistics.mean(sa) - statistics.mean(sb)
    ring = (statistics.mean(ra) - statistics.mean(rb)) if rb and ra else 0.0
    noise = statistics.pstdev(sb) or 0.1
    return {"site_before": round(statistics.mean(sb), 3), "site_after": round(statistics.mean(sa), 3),
            "net_rise": round(site - ring, 3), "noise": round(noise, 3), "significant": (site - ring) > 2 * noise}
