"""Solar position (NOAA algorithm, ~0.01° accuracy): azimuth (degrees from north, clockwise) and elevation."""
import math
from datetime import datetime, timezone


def sun_position(lat, lon, when):
    if when.tzinfo:
        when = when.astimezone(timezone.utc).replace(tzinfo=None)
    jd = (when - datetime(2000, 1, 1, 12)).total_seconds() / 86400 + 2451545.0
    t = (jd - 2451545.0) / 36525
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    mr = math.radians(m)
    c = math.sin(mr) * (1.914602 - t * (0.004817 + 0.000014 * t)) + math.sin(2 * mr) * (0.019993 - 0.000101 * t) + math.sin(3 * mr) * 0.000289
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    app_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    eps0 = 23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60
    eps = eps0 + 0.00256 * math.cos(math.radians(omega))
    decl = math.degrees(math.asin(math.sin(math.radians(eps)) * math.sin(math.radians(app_long))))
    y = math.tan(math.radians(eps / 2)) ** 2
    l0r = math.radians(l0)
    eqt = 4 * math.degrees(y * math.sin(2 * l0r) - 2 * e * math.sin(mr) + 4 * e * y * math.sin(mr) * math.cos(2 * l0r)
                           - 0.5 * y * y * math.sin(4 * l0r) - 1.25 * e * e * math.sin(2 * mr))
    minutes = when.hour * 60 + when.minute + when.second / 60
    tst = (minutes + eqt + 4 * lon) % 1440
    ha = tst / 4 - 180 if tst / 4 >= 0 else tst / 4 + 180
    latr, dr, har = math.radians(lat), math.radians(decl), math.radians(ha)
    zen = math.degrees(math.acos(max(-1, min(1, math.sin(latr) * math.sin(dr) + math.cos(latr) * math.cos(dr) * math.cos(har)))))
    el = 90 - zen
    az = math.degrees(math.atan2(math.sin(har), math.cos(har) * math.sin(latr) - math.tan(dr) * math.cos(latr))) + 180
    return {"azimuth": round(az % 360, 2), "elevation": round(el, 2)}


def shadow_azimuth(sun_az):
    """Shadows point away from the sun."""
    return (sun_az + 180) % 360


def shadow_length_ratio(elevation):
    """Shadow length / object height."""
    return math.inf if elevation <= 0 else 1 / math.tan(math.radians(elevation))
