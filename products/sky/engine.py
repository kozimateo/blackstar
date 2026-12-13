"""Sky Sweep lookups: NASA Exoplanet Archive (public TAP service) for one star at a time.
Nothing a visitor types is stored or cached. The cross-check uses the same rule as tools/skysweep/skysweep.py:
same star and the same period (or 2x, 1/2, 3x, 1/3 of it) as something on file means it is already known."""
import re

import httpx

TAP = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
ALIASES = (1, 2, 0.5, 3, 1 / 3)
TOLERANCE = 0.01
TOI_STATUS = {"PC": "PLANET CANDIDATE", "APC": "AMBIGUOUS CANDIDATE", "CP": "CONFIRMED", "KP": "KNOWN PLANET",
              "FP": "FALSE POSITIVE", "FA": "FALSE ALARM"}


class BadQuery(ValueError):
    pass


def parse_target(q):
    """('tic', 307210830) | ('toi', 700) | ('name', 'WASP-18'). Only letters, digits, space . + - _ are allowed,
    so nothing can break out of the query text."""
    q = (q or "").strip()
    if not 2 <= len(q) <= 60:
        raise BadQuery("Type a TIC number (like 307210830) or a star or planet name (like WASP-18).")
    if not re.fullmatch(r"[A-Za-z0-9 .+_\-]+", q):
        raise BadQuery("Use only letters, digits, spaces and . + - _ in the name.")
    m = re.fullmatch(r"(?:tic[ _-]?)?(\d{1,12})", q, re.I)
    if m:
        return "tic", int(m.group(1))
    m = re.fullmatch(r"toi[ _-]?(\d{1,6})(?:\.\d+)?", q, re.I)
    if m:
        return "toi", int(m.group(1))
    return "name", re.sub(r"\s+", " ", q)


def tap(query, transport=None):
    with httpx.Client(transport=transport, timeout=30, follow_redirects=False) as c:
        r = c.get(TAP, params={"query": query, "format": "json"})
    if r.status_code != 200:
        raise RuntimeError(f"NASA Exoplanet Archive answered {r.status_code}")
    return r.json()


def _tic(v):
    m = re.search(r"(\d+)", str(v or ""))
    return int(m.group(1)) if m else None


def lookup(q, transport=None):
    kind, val = parse_target(q)
    conf_cols = "pl_name, hostname, tic_id, pl_orbper, pl_rade, pl_bmasse, discoverymethod, disc_year, disc_facility, sy_dist, ra, dec"
    if kind == "tic":
        conf = tap(f"select top 30 {conf_cols} from pscomppars where tic_id = 'TIC {val}'", transport)
        tics = {val}
    elif kind == "toi":
        conf = []
        tics = set()
    else:
        like = val.replace("_", "").replace("%", "")
        conf = tap(f"select top 30 {conf_cols} from pscomppars where upper(hostname) like upper('{like}%') or upper(pl_name) like upper('{like}%') order by pl_name", transport)
        tics = {t for t in (_tic(r.get("tic_id")) for r in conf) if t}
    if kind == "toi":
        tois = tap(f"select top 30 toi, tid, pl_orbper, pl_rade, tfopwg_disp, st_dist, ra, dec from toi where toi >= {val} and toi < {val + 1} order by toi", transport)
        tics = {int(r["tid"]) for r in tois if r.get("tid")}
    elif tics:
        ids = ", ".join(str(t) for t in sorted(tics)[:10])
        tois = tap(f"select top 60 toi, tid, pl_orbper, pl_rade, tfopwg_disp, st_dist, ra, dec from toi where tid in ({ids}) order by toi", transport)
    else:
        tois = []
    first = (conf or tois or [{}])[0]
    tic = sorted(tics)[0] if tics else None
    star = {"tic": tic, "name": first.get("hostname"), "ra": first.get("ra"), "dec": first.get("dec"),
            "dist_pc": first.get("sy_dist") or first.get("st_dist"),
            "exofop": f"https://exofop.ipac.caltech.edu/tess/target.php?id={tic}" if tic else None}
    planets = [{"name": r["pl_name"], "period_d": r.get("pl_orbper"), "radius_earth": r.get("pl_rade"), "mass_earth": r.get("pl_bmasse"),
                "method": r.get("discoverymethod"), "year": r.get("disc_year"), "facility": r.get("disc_facility")} for r in conf]
    candidates = [{"name": f"TOI-{r['toi']}", "period_d": r.get("pl_orbper"), "radius_earth": r.get("pl_rade"),
                   "status": TOI_STATUS.get(r.get("tfopwg_disp"), r.get("tfopwg_disp") or "UNKNOWN")} for r in tois]
    return {"query": q, "found": bool(planets or candidates), "star": star, "planets": planets, "candidates": candidates}


def crosscheck(tic, period, transport=None):
    """Is a dip of this period on this star already on file?"""
    if not (0.1 <= period <= 2000):
        raise BadQuery("The period should be between 0.1 and 2000 days.")
    info = lookup(f"TIC {int(tic)}", transport)
    on_file = [(p["name"], p["period_d"], "CONFIRMED") for p in info["planets"]] + [(c["name"], c["period_d"], c["status"]) for c in info["candidates"]]
    for name, p, status in on_file:
        if not p:
            continue
        for mult in ALIASES:
            if abs(period - p * mult) / (p * mult) < TOLERANCE:
                if status in ("CONFIRMED", "KNOWN PLANET"):
                    verdict = "KNOWN PLANET"
                elif status in ("FALSE POSITIVE", "FALSE ALARM"):
                    verdict = "KNOWN FALSE POSITIVE"
                else:
                    verdict = "KNOWN CANDIDATE"
                return {"verdict": verdict, "match": name, "match_period_d": p, "alias": round(mult, 3), "status": status, "star": info["star"]}
    verdict = "NOT ON FILE" if not on_file else "NEW PERIOD ON A STAR WITH OTHER ENTRIES"
    return {"verdict": verdict, "match": None, "match_period_d": None, "alias": None, "status": None, "star": info["star"],
            "other_entries": [{"name": n, "period_d": p} for n, p, _ in on_file if p]}
