"""W5 Election Fingerprint: established election-forensics tests on official polling-station results.

EF01 turnout vs winner-share fingerprint (Klimek et al. 2012): a cloud smeared towards 100%/100% and a strong positive
     turnout-share correlation are the ballot-stuffing signature. Measured per region as the excess of stations above
     80%/80% over what a Gaussian fitted to the region's central stations predicts (Poisson p-value).
EF02 round-percentage spikes (Kobak, Shpilkin & Pshenichnikov 2016): too many stations whose turnout or winner share is
     an exact whole percent; expected counts come from binomial resampling of each station (p-value by simulation).
EF03 last-digit test on vote counts ≥ 100 (chi-square; small counts excluded because their last digits aren't uniform).
EF04 stations (≥ 100 registered) with 100% turnout or 100% for one party.
EF05 change against the same station's previous result beyond the national swing (robust z > 5).
EF06 reporting time: later-reporting stations with a higher winner share (Spearman, when report times are published).
Wording everywhere: "statistical anomaly, needs checking". Never "fraud". Method and code are published."""
import math
import random
from collections import Counter, defaultdict

ALPHA = 0.001


def _stations(session, election):
    from core.models import ElectionStation
    return session.query(ElectionStation).filter(ElectionStation.election == election).all()


def _winner(stations):
    tot = Counter()
    for s in stations:
        tot.update(s.votes or {})
    return tot.most_common(1)[0][0] if tot else None


def shares(stations, winner):
    out = []
    for s in stations:
        if not s.registered or not s.cast or not s.valid:
            continue
        out.append((s, s.cast / s.registered, (s.votes or {}).get(winner, 0) / s.valid))
    return out


# ---------------------------------------------------------------- EF01
def fingerprint_2d(rows, bins=50):
    """2D histogram (turnout × winner share), weighted by voters, for the page."""
    h = [[0] * bins for _ in range(bins)]
    for s, t, w in rows:
        if 0 <= t <= 1 and 0 <= w <= 1:
            h[min(bins - 1, int(w * bins))][min(bins - 1, int(t * bins))] += s.cast
    return h


def core_params(rows):
    """Robust centre and spread (median, IQR/1.349) of turnout and winner share."""
    ts, ws = sorted(t for _, t, _ in rows), sorted(w for _, _, w in rows)
    q = lambda a, p: a[int(p * (len(a) - 1))]
    return (q(ts, .5), max(1e-3, (q(ts, .75) - q(ts, .25)) / 1.349), q(ws, .5), max(1e-3, (q(ws, .75) - q(ws, .25)) / 1.349))


def corner_excess(rows, thr=0.8, ref=None):
    """Observed vs expected number of stations with turnout > thr and winner share > thr. The expectation comes from a
    2D Gaussian fitted to the central half of the region's own stations, or (ref) of the whole country's stations —
    the second form catches regions that are shifted as a whole (Klimek et al. compare against the national cloud).
    Returns (observed, expected, p, correlation)."""
    if len(rows) < 30:
        return None
    ts, ws = [t for _, t, _ in rows], [w for _, _, w in rows]
    mt, st, mw, sw = ref or core_params(rows)
    n = len(rows)
    tail = lambda m, s: 0.5 * math.erfc((thr - m) / (s * math.sqrt(2)))
    expected = n * tail(mt, st) * tail(mw, sw)
    observed = sum(1 for t, w in zip(ts, ws) if t > thr and w > thr)
    p = _poisson_sf(observed, max(expected, 1e-9))
    corr = _pearson(ts, ws)
    return observed, expected, p, corr


def _poisson_sf(k, lam):
    if k <= 0:
        return 1.0
    # P(X >= k) via log-space sum of the lower tail
    lower, term = 0.0, math.exp(-lam)
    for i in range(k):
        lower += term
        term *= lam / (i + 1)
        if term == 0 and i > lam:
            break
    if lam >= 700:   # normal approximation for large expectations
        return 0.5 * math.erfc((k - 0.5 - lam) / math.sqrt(2 * lam))
    return max(0.0, 1 - lower)


def _pearson(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va, vb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
    return cov / math.sqrt(va * vb) if va and vb else 0.0


# ---------------------------------------------------------------- EF02
def _is_round(k, n, tol=None):
    """True if 100*k/n is a whole number (the closest integer percent is reachable only by exact k)."""
    if n <= 0:
        return False
    x = 100 * k / n
    return abs(x - round(x)) < (50 / n if tol is None else tol) and 0 < round(x) < 100 and abs(x - round(x)) < 0.5 * 100 / n


def integer_spikes(rows, winner, sims=100, seed=1, multiple=1):
    """Kobak-style test: stations with whole-percent turnout or winner share, vs binomial resampling."""
    rnd = random.Random(seed)
    data = [(s.registered, s.cast, s.valid, (s.votes or {}).get(winner, 0)) for s, _, _ in rows if s.registered >= 100 and s.valid >= 100]
    if len(data) < 200:
        return None

    def count(rows_):
        c = 0
        for reg, cast, valid, win in rows_:
            for k, n in ((cast, reg), (win, valid)):
                x = 100 * k / n
                if abs(x - round(x)) * n / 100 < 0.5 and round(x) % multiple == 0 and 0 < round(x) < 100:
                    c += 1
        return c
    obs = count(data)
    exp = []
    for _ in range(sims):
        sim = []
        for reg, cast, valid, win in data:
            c2 = _binom(rnd, reg, cast / reg)
            w2 = _binom(rnd, valid, win / valid)
            sim.append((reg, c2, valid, w2))
        exp.append(count(sim))
    mean = sum(exp) / len(exp)
    sd = math.sqrt(sum((e - mean) ** 2 for e in exp) / max(1, len(exp) - 1)) or 1.0
    z = (obs - mean) / sd
    p = 0.5 * math.erfc(z / math.sqrt(2))      # normal tail from the simulated spread (finer than counting sims)
    return {"observed": obs, "expected": round(mean, 1), "sd": round(sd, 1), "z": round(z, 2), "p": p, "excess": round(obs - mean, 1)}


def _binom(rnd, n, p):
    if n < 50:
        return sum(rnd.random() < p for _ in range(n))
    mu, sd = n * p, math.sqrt(max(n * p * (1 - p), 1e-9))
    return max(0, min(n, int(round(rnd.gauss(mu, sd)))))


def turnout_histogram(rows, step=0.1):
    """Voters by turnout in 0.1% bins (the comb of spikes is visible on the page)."""
    h = Counter()
    for s, t, _ in rows:
        h[round(min(100, t * 100) / step) * step] += s.cast
    return sorted(h.items())


# ---------------------------------------------------------------- EF03, EF04
def last_digits(stations, min_count=100):
    obs = Counter()
    for s in stations:
        for v in (s.votes or {}).values():
            if v >= min_count:
                obs[v % 10] += 1
    n = sum(obs.values())
    if n < 200:
        return None
    exp = n / 10
    chi2 = sum((obs.get(d, 0) - exp) ** 2 / exp for d in range(10))
    return {"n": n, "chi2": round(chi2, 2), "p": _chi2_sf(chi2, 9), "digits": [obs.get(d, 0) for d in range(10)]}


def _chi2_sf(x, k):
    """Survival function of chi-square via the regularised upper gamma (series / continued fraction)."""
    a, xx = k / 2, x / 2
    if xx <= 0:
        return 1.0
    if xx < a + 1:
        term = s = 1 / a
        for n in range(1, 500):
            term *= xx / (a + n)
            s += term
            if term < s * 1e-12:
                break
        return max(0.0, 1 - s * math.exp(-xx + a * math.log(xx) - math.lgamma(a)))
    b, c, d = xx + 1 - a, 1e300, 1 / (xx + 1 - a)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-12:
            break
    return min(1.0, math.exp(-xx + a * math.log(xx) - math.lgamma(a)) * h)


def full_stations(stations, winner, min_reg=100):
    out = []
    for s in stations:
        if (s.registered or 0) < min_reg or not s.valid:
            continue
        if s.cast >= s.registered or (s.votes or {}).get(winner, 0) >= s.valid:
            out.append(s)
    return out


# ---------------------------------------------------------------- EF05, EF06
def swing_outliers(cur, prev, winner, prev_winner=None, z=5.0):
    prev_winner = prev_winner or winner
    pm = {s.station_key: s for s in prev}
    pairs = []
    for s in cur:
        p = pm.get(s.station_key)
        if p and s.valid and p.valid:
            pairs.append((s, (s.votes or {}).get(winner, 0) / s.valid - (p.votes or {}).get(prev_winner, 0) / p.valid))
    if len(pairs) < 50:
        return []
    d = sorted(x for _, x in pairs)
    med = d[len(d) // 2]
    mad = sorted(abs(x - med) for x in d)[len(d) // 2] * 1.4826 or 1e-6
    return [(s, x, (x - med) / mad) for s, x in pairs if abs((x - med) / mad) > z]


def reporting_time(rows):
    timed = [(s.reported_at, w) for s, _, w in rows if s.reported_at]
    if len(timed) < 50:
        return None
    timed.sort()
    ranks_t = list(range(len(timed)))
    ws = [w for _, w in timed]
    order = sorted(range(len(ws)), key=lambda i: ws[i])
    ranks_w = [0] * len(ws)
    for r, i in enumerate(order):
        ranks_w[i] = r
    rho = _pearson(ranks_t, ranks_w)
    zval = rho * math.sqrt(len(ws) - 1)
    return {"rho": round(rho, 3), "p": 0.5 * math.erfc(zval / math.sqrt(2)), "n": len(ws)}


# ---------------------------------------------------------------- run
def analyse(session, election, previous=None, sims=60):
    """All tests per region and nationally. Returns a dict for the page and the detectors."""
    st = _stations(session, election)
    winner = _winner(st)
    by_region = defaultdict(list)
    for s in st:
        by_region[s.region or "?"].append(s)
    prev = _stations(session, previous) if previous else []
    prev_by_key = {s.station_key: s for s in prev}
    all_rows = shares(st, winner)
    nat_ref = core_params(all_rows) if len(all_rows) >= 100 else None
    regions = []
    for reg, ss in sorted(by_region.items()):
        rows = shares(ss, winner)
        ce = corner_excess(rows)
        cn = corner_excess(rows, ref=nat_ref) if nat_ref else None
        spikes = integer_spikes(rows, winner, sims=sims) if len(rows) >= 200 else None
        ld = last_digits(ss)
        full = full_stations(ss, winner)
        sw = swing_outliers(ss, [prev_by_key[s.station_key] for s in ss if s.station_key in prev_by_key], winner) if prev else []
        rt = reporting_time(rows)
        regions.append({"region": reg, "stations": len(ss), "voters": sum(s.cast or 0 for s in ss),
                        "turnout": round(sum(s.cast or 0 for s in ss) / max(1, sum(s.registered or 0 for s in ss)), 4),
                        "winner_share": round(sum((s.votes or {}).get(winner, 0) for s in ss) / max(1, sum(s.valid or 0 for s in ss)), 4),
                        "ef01": {"observed": ce[0], "expected": round(ce[1], 2), "p": ce[2], "corr": round(ce[3], 3)} if ce else None,
                        "ef01_national": {"observed": cn[0], "expected": round(cn[1], 2), "p": cn[2], "share": round(cn[0] / len(rows), 3)} if cn else None,
                        "ef02": spikes, "ef03": ld, "ef04": [s.station_key for s in full][:200], "ef04_n": len(full),
                        "ef05": [{"station": s.station_key, "change": round(x, 3), "z": round(zv, 1)} for s, x, zv in sw][:200],
                        "ef06": rt})
    rows = shares(st, winner)
    return {"election": election, "winner": winner, "stations": len(st), "regions": regions,
            "national": {"ef01": dict(zip(("observed", "expected", "p", "corr"), corner_excess(rows) or ())),
                         "ef02": integer_spikes(rows, winner, sims=max(20, sims // 3)), "ef03": last_digits(st)},
            "fingerprint": fingerprint_2d(rows), "turnout_hist": turnout_histogram(rows)}


# ---------------------------------------------------------------- loaders
def load_csv(session, election, rows, mapping, source=None):
    """Generic loader: rows = iterable of dicts; mapping = {region, station, registered, cast, valid, parties: [cols],
    reported_at?}. Stores one ElectionStation per row."""
    from core.models import ElectionStation
    n = 0
    for r in rows:
        try:
            votes = {p: int(float(r[p] or 0)) for p in mapping["parties"]}
            reg = int(float(r[mapping["registered"]] or 0))
            cast = int(float(r[mapping["cast"]] or 0)) if isinstance(mapping["cast"], str) else sum(int(float(r[c] or 0)) for c in mapping["cast"])
            valid = int(float(r[mapping["valid"]] or 0)) if mapping.get("valid") else sum(votes.values())
        except (KeyError, ValueError):
            continue
        key = f"{r.get(mapping['region'], '')}|{r.get(mapping.get('district', ''), '')}|{r.get(mapping['station'], '')}"
        session.add(ElectionStation(election=election, station_key=key[:160], region=(r.get(mapping["region"]) or "")[:120],
                                    district=(r.get(mapping.get("district", ""), "") or "")[:120], registered=reg, cast=cast, valid=valid,
                                    votes=votes, source=source))
        n += 1
        if n % 5000 == 0:
            session.flush()
    session.flush()
    return n


def load_ru_cec(session, election, path):
    """Russian CEC polling-station table as published (scraped by S. Shpilkin; dkobak/elections format)."""
    import csv
    import io
    import zipfile
    z = zipfile.ZipFile(path)
    f = io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf8")
    rd = csv.DictReader(f)
    cols = rd.fieldnames
    fixed = {"region", "tik", "uik", "url"}
    reg = next(c for c in cols if c.startswith("Число избирателей, включенных"))
    cast_cols = [c for c in cols if c.startswith("Число избирательных бюллетеней, выданных")]
    valid = next(c for c in cols if c.startswith("Число действительных"))
    parties = [c for c in cols if c not in fixed and not c.startswith("Число")]
    return load_csv(session, election, rd, {"region": "region", "district": "tik", "station": "uik", "registered": reg,
                                            "cast": cast_cols, "valid": valid, "parties": parties}, source="CEC Russia (via dkobak/elections)")


def simulate_clean(n_regions=10, per_region=600, seed=0):
    """A clean synthetic election (binomial voting around smooth regional means) for false-positive checks."""
    rnd = random.Random(seed)
    out = []
    for r in range(n_regions):
        mt, mw = rnd.uniform(0.45, 0.7), rnd.uniform(0.35, 0.6)
        for i in range(per_region):
            reg = rnd.randint(300, 3000)
            t = min(0.97, max(0.1, rnd.gauss(mt, 0.07)))
            w = min(0.97, max(0.05, rnd.gauss(mw, 0.08)))
            cast = _binom(rnd, reg, t)
            valid = max(1, cast - _binom(rnd, cast, 0.015))
            a = _binom(rnd, valid, w)
            b = _binom(rnd, valid - a, 0.6)
            out.append({"region": f"R{r}", "station": str(i), "registered": reg, "cast": cast, "valid": valid, "A": a, "B": b, "C": valid - a - b})
    return out


def _path(election):
    from pathlib import Path
    from core import config
    p = Path(config.DATA_DIR) / "elections"
    p.mkdir(parents=True, exist_ok=True)
    return p / f"{election}.json"


def run(session, election, previous=None, sims=60):
    """Analyse and save the result for the page and the detectors."""
    import json
    res = analyse(session, election, previous, sims)
    _path(election).write_text(json.dumps(res, default=str))
    return res


def saved(election):
    import json
    p = _path(election)
    return json.loads(p.read_text()) if p.exists() else None


def saved_all():
    from core import config
    from pathlib import Path
    import json
    d = Path(config.DATA_DIR) / "elections"
    return [json.loads(p.read_text()) for p in sorted(d.glob("*.json"))] if d.exists() else []
