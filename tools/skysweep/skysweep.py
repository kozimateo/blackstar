#!/usr/bin/env python3
"""
SKYSWEEP — hunt for planets in public space-telescope data and check every signal
against everything humanity has already found.

  python skysweep.py sync                         # download all known planets + candidates (NASA Exoplanet Archive)
  python skysweep.py hunt --tic 307210830         # scan one star
  python skysweep.py hunt --sector 14 --limit 50  # scan 50 stars TESS watched in sector 14
  python skysweep.py hunt --targets my_list.txt   # scan your own list of TIC ids
  python skysweep.py report                       # build report.html (table, plots, 3D map)

Pipeline per star:
  TESS light curves (MAST) -> clean + flatten -> Box Least Squares transit search (repeat: mask & search again)
  -> vetting (SNR, odd/even, secondary eclipse, size, shape) -> cross-match:
     KNOWN PLANET / KNOWN CANDIDATE (TOI) / ECLIPSING BINARY? / NEW CANDIDATE / FALSE ALARM
"""
import argparse, base64, io, json, math, os, sqlite3, sys, time, warnings, urllib.parse, urllib.request
from concurrent.futures import ProcessPoolExecutor

warnings.filterwarnings("ignore")
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "skysweep.db")
CACHE = os.path.join(HERE, "cache")
TAP = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
R_SUN_IN_R_EARTH = 109.1
R_EARTH_IN_R_JUP = 11.21


# =============================================================== database ===
def db():
    con = sqlite3.connect(DB, timeout=120)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS known (source TEXT, name TEXT, tic INTEGER, period REAL, rp_earth REAL,
        ra REAL, dec REAL, dist_pc REAL, disposition TEXT, method TEXT, year INTEGER);
    CREATE INDEX IF NOT EXISTS known_tic ON known(tic);
    CREATE TABLE IF NOT EXISTS stars (tic INTEGER PRIMARY KEY, ra REAL, dec REAL, dist_pc REAL, tmag REAL,
        teff REAL, rstar REAL, sectors TEXT, npts INTEGER, scanned_at TEXT, status TEXT);
    CREATE TABLE IF NOT EXISTS signals (id INTEGER PRIMARY KEY AUTOINCREMENT, tic INTEGER, n INTEGER,
        period REAL, t0 REAL, duration_h REAL, depth_ppm REAL, snr REAL, ntransits INTEGER,
        rp_earth REAL, odd_even_sigma REAL, secondary_sigma REAL, score REAL, label TEXT, match TEXT,
        flags TEXT, plot TEXT, found_at TEXT);
    CREATE TABLE IF NOT EXISTS wobbles (source_id INTEGER PRIMARY KEY, ra REAL, dec REAL, dist_pc REAL, gmag REAL,
        bp_rp REAL, mstar REAL, mstar_src TEXT, period_d REAL, ecc REAL, a0_mas REAL, a_au REAL, mc_mj REAL,
        sol_type TEXT, significance REAL, ruwe REAL, label TEXT, match TEXT, flags TEXT, found_at TEXT);
    """)
    have = {r[1] for r in con.execute("PRAGMA table_info(signals)")}
    for col, typ in (("pix_verdict", "TEXT"), ("pix_offset", "REAL"), ("pix_sigma", "REAL"), ("pix_plot", "TEXT"), ("gaia_note", "TEXT")):
        if col not in have: con.execute(f"ALTER TABLE signals ADD COLUMN {col} {typ}")
    if "facility" not in {r[1] for r in con.execute("PRAGMA table_info(known)")}: con.execute("ALTER TABLE known ADD COLUMN facility TEXT")
    have = {r[1] for r in con.execute("PRAGMA table_info(stars)")}
    if "gaia" not in have: con.execute("ALTER TABLE stars ADD COLUMN gaia TEXT")
    return con


def tap(query):
    url = TAP + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    with urllib.request.urlopen(url, timeout=180) as r:
        return json.load(r)


GAIA_TAP = "https://gea.esac.esa.int/tap-server/tap/sync"


def gaia_async(query, max_wait=900):
    """Long Gaia queries: submit a job, poll, download (the quick endpoint gives up after ~1-2 min)."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kw): return None
    data = urllib.parse.urlencode({"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "PHASE": "RUN", "QUERY": query}).encode()
    opener = urllib.request.build_opener(NoRedirect)
    try:
        r = opener.open(GAIA_TAP.replace("/sync", "/async"), data, timeout=120); job = r.geturl()
    except urllib.error.HTTPError as e:
        if e.code not in (302, 303): raise
        job = e.headers["Location"]
    t0 = time.time()
    while time.time() - t0 < max_wait:
        phase = urllib.request.urlopen(job + "/phase", timeout=60).read().decode().strip()
        if phase == "COMPLETED": break
        if phase in ("ERROR", "ABORTED"): raise RuntimeError(f"Gaia job {phase}")
        time.sleep(5)
    else:
        raise TimeoutError("Gaia job still running")
    return urllib.request.urlopen(job + "/results/result", timeout=300).read().decode()


def gaia(query, timeout=300, long=False):
    """ESA Gaia DR3 archive (ADQL) -> list of dicts (empty strings -> None)."""
    import csv
    if long:
        text = gaia_async(query)
    else:
        body = urllib.parse.urlencode({"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": query}).encode()
        with urllib.request.urlopen(GAIA_TAP, body, timeout=timeout) as r:      # POST: long id lists fit
            text = r.read().decode()
    rows = list(csv.DictReader(io.StringIO(text)))
    out = []
    for r in rows:
        d = {}
        for k, v in r.items():
            if v in ("", None): d[k] = None
            else:
                try: d[k] = float(v) if k not in ("source_id", "nss_solution_type", "phot_variable_flag") else v
                except ValueError: d[k] = v
        out.append(d)
    return out


def tic_num(s):
    try:
        return int(str(s).replace("TIC", "").strip())
    except Exception:
        return None


# =================================================================== sync ===
def cmd_sync(a):
    """Every confirmed planet + every TESS candidate (TOI) + Kepler candidates (KOI) into the local db."""
    con = db(); cur = con.cursor()
    cur.execute("DELETE FROM known")
    print("confirmed planets ...", end=" ", flush=True)
    rows = tap("select pl_name, tic_id, pl_orbper, pl_rade, ra, dec, sy_dist, discoverymethod, disc_year, disc_facility from pscomppars")
    cur.executemany("INSERT INTO known (source,name,tic,period,rp_earth,ra,dec,dist_pc,disposition,method,year,facility) VALUES ('CONFIRMED',?,?,?,?,?,?,?,'CONFIRMED',?,?,?)",
                    [(r["pl_name"], tic_num(r["tic_id"]), r["pl_orbper"], r["pl_rade"], r["ra"], r["dec"], r["sy_dist"],
                      r["discoverymethod"], r["disc_year"], r["disc_facility"]) for r in rows])
    print(len(rows))
    print("TESS candidates (TOI) ...", end=" ", flush=True)
    rows = tap("select toi, tid, pl_orbper, pl_rade, ra, dec, st_dist, tfopwg_disp from toi")
    cur.executemany("INSERT INTO known (source,name,tic,period,rp_earth,ra,dec,dist_pc,disposition,method,year) VALUES ('TOI',?,?,?,?,?,?,?,?,'Transit',NULL)",
                    [(f"TOI-{r['toi']}", r["tid"], r["pl_orbper"], r["pl_rade"], r["ra"], r["dec"], r["st_dist"],
                      {"PC": "PLANET CANDIDATE", "CP": "CONFIRMED", "KP": "KNOWN PLANET", "FP": "FALSE POSITIVE",
                       "FA": "FALSE ALARM", "APC": "AMBIGUOUS"}.get(r["tfopwg_disp"], r["tfopwg_disp"])) for r in rows])
    print(len(rows))
    print("Kepler candidates (KOI) ...", end=" ", flush=True)
    rows = tap("select kepoi_name, koi_period, koi_prad, ra, dec, koi_disposition from cumulative")
    cur.executemany("INSERT INTO known (source,name,tic,period,rp_earth,ra,dec,dist_pc,disposition,method,year) VALUES ('KOI',?,NULL,?,?,?,?,NULL,?,'Transit',NULL)",
                    [(r["kepoi_name"], r["koi_period"], r["koi_prad"], r["ra"], r["dec"], r["koi_disposition"]) for r in rows])
    print(len(rows))
    con.commit()
    n = cur.execute("select count(*) from known").fetchone()[0]
    print(f"local catalogue: {n:,} known planets/candidates")


# ================================================================== hunt ====
def retry(fn, tries=4):
    for k in range(tries):
        try:
            return fn()
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(2 + 3 * k)


def get_lightcurve(tic, max_sectors):
    import lightkurve as lk
    sr = retry(lambda: lk.search_lightcurve(f"TIC {tic}", mission="TESS"))
    if len(sr) == 0:
        return None, []
    # best data first: SPOC 2-min, then TESS-SPOC / QLP full-frame-image light curves
    order = {"SPOC": 0, "TESS-SPOC": 1, "QLP": 2}
    tab = sr.table
    keep = [i for i in range(len(sr)) if str(tab["author"][i]) in order]
    if not keep:
        return None, []
    def rank(i):   # SPOC 2-min first, then 20-s, then full-frame products
        ex = float(tab["exptime"][i]); au = order[str(tab["author"][i])]
        return (au, 0 if abs(ex - 120) < 1 else 1 if ex < 60 else 2)
    keep.sort(key=rank)
    best = {}                                   # one product per sector, best pipeline first
    for i in keep:
        try:
            secn = int(str(tab["mission"][i]).split()[-1])
        except Exception:
            continue
        best.setdefault(secn, i)
    secs = sorted(best)
    runs, cur = [], []
    for sn in secs:                             # longest run of (nearly) consecutive sectors
        if cur and sn - cur[-1] > 2:
            runs.append(cur); cur = []
        cur.append(sn)
    if cur: runs.append(cur)
    run = max(runs, key=len)[-max_sectors:]
    pick = [best[sn] for sn in run]
    seen = {f"S{sn}" for sn in run}
    lcs = []
    for i in pick:
        try:
            lc = retry(lambda: sr[i].download(download_dir=CACHE, quality_bitmask="default"))
            if lc is None:
                continue
            col = "pdcsap_flux" if "pdcsap_flux" in lc.columns else "flux"
            lc = lc.select_flux(col) if col != "flux" else lc
            lcs.append(lc.remove_nans().normalize())
        except Exception:
            continue
    if not lcs:
        return None, []
    lc = lk.LightCurveCollection(lcs).stitch()
    return lc, sorted(seen)


def star_info(tic, lc):
    m = lc.meta
    info = dict(ra=m.get("RA_OBJ"), dec=m.get("DEC_OBJ"), tmag=m.get("TESSMAG"), teff=m.get("TEFF"), rstar=m.get("RADIUS"), dist=None)
    try:
        from astroquery.mast import Catalogs
        t = Catalogs.query_criteria(catalog="Tic", ID=tic)
        if len(t):
            info["dist"] = float(t["d"][0]) if t["d"][0] else None
            if not info["rstar"] and t["rad"][0]:
                info["rstar"] = float(t["rad"][0])
            if not info["teff"] and t["Teff"][0]:
                info["teff"] = float(t["Teff"][0])
    except Exception:
        pass
    return info


def in_transit(t, P, width, T0):
    """Points within width/2 of a transit (width capped so it never covers the whole orbit)."""
    w = min(width, 0.45 * P)
    return np.abs(((t - T0 + 0.5 * P) % P) - 0.5 * P) < w / 2


def search(lc, a):
    """Iterative Box Least Squares: find the strongest dip train, mask it, look again."""
    from astropy.timeseries import BoxLeastSquares
    cad = float(np.nanmedian(np.diff(lc.time.value)))                  # days per point
    wl = int(a.window_days / cad) | 1                                      # window in real time, odd length
    flat = lc.flatten(window_length=max(wl, 31)).remove_outliers(sigma_upper=3, sigma_lower=20)
    if cad < 1.5 / 1440 and len(flat) > 60000:                             # 20-s data: bin to 2 min for speed
        flat = flat.bin(time_bin_size=2 / 1440).remove_nans()
    t = np.asarray(flat.time.value, float); f = np.asarray(flat.flux.value, float)
    e = np.asarray(flat.flux_err.value, float) if flat.flux_err is not None else np.full_like(f, np.nanstd(f))
    ok = np.isfinite(t) & np.isfinite(f) & np.isfinite(e)
    t, f, e = t[ok], f[ok], e[ok]
    if len(t) < 300: return [], flat
    span = t.max() - t.min()
    pmax = min(a.pmax, span / 2.5)
    durations = np.array([0.03, 0.05, 0.08, 0.12, 0.17, 0.25])
    found, mask = [], np.ones_like(t, bool)
    for k in range(a.max_signals):
        tt, ff, ee = t[mask], f[mask], e[mask]
        bls = BoxLeastSquares(tt, ff, ee)
        base = tt.max() - tt.min()
        # frequency step so a period error drifts < 1/3 of the shortest transit over the whole baseline
        df = durations.min() / base ** 2 / 3
        nf = int((1 / a.pmin - 1 / pmax) / df)
        if nf > a.nperiods_max:
            nf = a.nperiods_max
        periods = 1 / np.linspace(1 / pmax, 1 / a.pmin, nf)
        res = bls.power(periods, durations, objective="likelihood")
        i = int(np.nanargmax(res.power))
        if not np.isfinite(res.depth_snr[i]): res.depth_snr[i] = 0
        P, T0, D, depth = float(res.period[i]), float(res.transit_time[i]), float(res.duration[i]), float(res.depth[i])
        if not np.isfinite(depth) or depth <= 0:
            break
        # refine duration on a fine grid around the winner, then measure depth from the transit core
        fine = np.clip(np.linspace(D * 0.5, D * 1.3, 12), 0.01, None)
        dp = min(P * P * durations.min() / max(base, 1.0) / 3 * 2, 0.02 * P)
        fine = fine[fine < 0.4 * (P - dp)]
        if len(fine) == 0: fine = np.array([min(D, 0.3 * P)])
        r2 = bls.power(np.linspace(P - dp, P + dp, 81), fine, objective="snr")
        j = int(np.nanargmax(r2.power)); P, T0, D = float(r2.period[j]), float(r2.transit_time[j]), float(r2.duration[j])
        ph = ((tt - T0 + 0.5 * P) % P) - 0.5 * P
        core, oot = np.abs(ph) < 0.25 * D, np.abs(ph) > 1.0 * D
        if core.sum() > 5 and oot.sum() > 50:
            depth = float(np.median(ff[oot]) - np.median(ff[core]))
        if any(abs(P - q["period"] * m) / (q["period"] * m) < 0.01 for q in found for m in (1, 2, 0.5, 3, 1 / 3)):
            mask &= ~in_transit(t, P, D * 3, T0); continue      # same planet again (alias / leftover) -> skip
        # shape test: a transit is a flat-bottomed box; star spots / pulsation are smooth waves
        phi = ((tt - T0) / P) % 1.0
        sig_n = 1.4826 * np.median(np.abs(ff - np.median(ff))) or 1e-4
        intr = in_transit(tt, P, D, T0)
        box = np.where(intr, np.median(ff[~intr]) - depth, np.median(ff[~intr]))
        X = np.column_stack([np.ones_like(phi)] + [fn(2 * np.pi * k * phi) for k in (1, 2) for fn in (np.sin, np.cos)])
        coef, *_ = np.linalg.lstsq(X, ff, rcond=None)
        chi_box = float(np.sum((ff - box) ** 2)) / sig_n ** 2
        chi_sine = float(np.sum((ff - X @ coef) ** 2)) / sig_n ** 2
        shape = chi_sine - chi_box            # > 0: box fits better (transit-like)
        st = bls.compute_stats(P, D, T0)
        snr = float(r2.depth_snr[j]) if np.isfinite(r2.depth_snr[j]) else float(res.depth_snr[i])
        ntr = int(np.sum(np.asarray(st["per_transit_count"]) > 0))
        d_odd, d_even = st["depth_odd"], st["depth_even"]
        oe = abs(d_odd[0] - d_even[0]) / math.hypot(d_odd[1], d_even[1]) if d_odd[1] > 0 and d_even[1] > 0 else 0.0
        oe_rel = abs(d_odd[0] - d_even[0]) / max(abs(depth), 1e-9)
        if oe_rel < 0.10: oe = min(oe, 2.9)          # tiny difference at huge SNR is noise, not a binary
        d_sec = st["depth_phased"]
        sec = d_sec[0] / d_sec[1] if d_sec[1] > 0 else 0.0
        if d_sec[0] < 0.10 * depth: sec = min(sec, 2.9)   # hot-Jupiter thermal eclipses are < 10% of the transit
        # power spectrum + folded curve for the plot
        found.append(dict(n=k + 1, period=P, t0=T0, duration_h=D * 24, depth=depth, snr=snr, ntransits=ntr, shape=float(shape),
                          oe=float(oe), sec=float(sec), t=tt, f=ff, periods=np.asarray(res.period), power=np.asarray(res.power)))
        if snr < a.min_snr:
            break
        mask &= ~in_transit(t, P, D * 2.5, T0)
    return found, flat


def vet(sig, info, a):
    """Score 0-100 and flags. A real planet: strong, repeated, same depth odd/even, no secondary eclipse, planet-sized, sane duration."""
    flags, score = [], 100.0
    rstar = info.get("rstar") or 1.0
    rp = math.sqrt(max(sig["depth"], 0)) * rstar * R_SUN_IN_R_EARTH
    sig["rp"] = rp
    if sig["snr"] < a.min_snr:
        flags.append("LOW SNR"); score -= 60
    elif sig["snr"] < a.min_snr * 1.5:
        score -= 15
    if sig["ntransits"] < 3:
        flags.append(f"ONLY {sig['ntransits']} TRANSITS"); score -= 25
    if sig["oe"] > 3:
        flags.append("ODD/EVEN DEPTHS DIFFER (EB?)"); score -= 35
    if sig["sec"] > 3:
        flags.append("SECONDARY ECLIPSE (EB?)"); score -= 35
    if rp > 2.0 * R_EARTH_IN_R_JUP:
        flags.append("TOO BIG FOR A PLANET (EB?)"); score -= 60
    if sig.get("shape", 99) < 25:
        flags.append("SMOOTH WAVE, NOT A TRANSIT (VARIABLE STAR?)"); score -= 60
    # expected max duration for a central transit, from stellar density (M ~ R^0.8 on the main sequence)
    mstar = max(0.1, rstar ** 1.25) if rstar < 3 else 1.5
    dmax_h = 13.0 * (sig["period"] / 365.25) ** (1 / 3) * (rstar / mstar ** (1 / 3)) * 24 / 24 * 1.6
    if sig["duration_h"] > max(dmax_h, 2.0) * 1.5:
        flags.append("TOO LONG FOR THIS STAR"); score -= 20
    if sig["period"] < 0.6 and sig["depth"] > 0.01:
        flags.append("SHORT + DEEP (EB?)"); score -= 20
    return max(0.0, min(100.0, score)), flags


def crossmatch(con, tic, info, P):
    """Same star + same period (or 2x / 0.5x) in any catalogue = already known."""
    rows = con.execute("select source, name, period, disposition from known where tic=?", (tic,)).fetchall()
    if not rows and info.get("ra") is not None:      # Kepler/KOI have no TIC: match by position (10 arcsec)
        ra, dec = info["ra"], info["dec"]; d = 10 / 3600
        rows = con.execute("select source, name, period, disposition from known where ra between ? and ? and dec between ? and ?",
                           (ra - d / max(0.05, math.cos(math.radians(dec))), ra + d / max(0.05, math.cos(math.radians(dec))), dec - d, dec + d)).fetchall()
    for src, name, p, disp in rows:
        if not p:
            continue
        for mult in (1, 2, 0.5, 3, 1 / 3):
            if abs(P - p * mult) / (p * mult) < 0.01:
                return src, name, disp, mult
    return None, (rows[0][1] if rows else None), None, None


# ===================================================== Gaia: other factors ==
# Main-sequence table (Pecaut & Mamajek, approx.): absolute G -> mass; Bp-Rp -> expected absolute G
MS_G_MASS = [(1.0, 2.2), (2.45, 1.6), (3.4, 1.3), (4.25, 1.08), (4.67, 1.0), (5.6, 0.88), (6.9, 0.70),
             (8.2, 0.57), (9.4, 0.45), (10.3, 0.36), (11.5, 0.23), (12.8, 0.16), (14.3, 0.10), (16.5, 0.085)]
MS_COLOUR_G = [(0.15, 2.0), (0.38, 2.45), (0.59, 3.4), (0.75, 4.25), (0.82, 4.67), (0.98, 5.6), (1.43, 6.9),
               (1.84, 8.2), (2.24, 9.4), (2.5, 10.3), (2.85, 11.5), (3.2, 12.8), (3.8, 14.3), (4.5, 16.5)]
M_JUP_IN_M_SUN = 1 / 1047.6


def ms_mass(abs_g):
    x, y = zip(*MS_G_MASS)
    return float(np.interp(abs_g, x, y))


def overluminous(abs_g, bp_rp):
    """How much brighter than a single main-sequence star of this colour (mag). ~0.75 = two equal stars."""
    if abs_g is None or bp_rp is None or not (0.15 < bp_rp < 4.5): return None
    x, y = zip(*MS_COLOUR_G)
    return float(np.interp(bp_rp, x, y)) - abs_g


def thiele_innes_a0(A, B, F, G):
    """Photocentre orbit semi-major axis (mas) from Gaia Thiele-Innes elements."""
    u = (A * A + B * B + F * F + G * G) / 2
    v = A * G - B * F
    return math.sqrt(u + math.sqrt(max(u * u - v * v, 0.0)))


def companion_mass(mstar, a1_au=None, P_days=None, K_kms=None, ecc=0.0):
    """True mass (astrometry) or minimum mass (radial velocity; = true mass if it transits), in Jupiter masses."""
    if not P_days or not mstar: return None
    Mc = 1e-3
    if a1_au:                                # astrometric: a1 = a_rel * Mc/(M*+Mc), a_rel^3 = (M*+Mc) P^2
        Pyr = P_days / 365.25
        for _ in range(60): Mc = a1_au * (mstar + Mc) ** (2 / 3) / Pyr ** (2 / 3)
    elif K_kms:                              # spectroscopic mass function, sin i = 1
        f = 1.0361e-7 * (1 - min(ecc or 0, .95) ** 2) ** 1.5 * K_kms ** 3 * P_days
        for _ in range(60): Mc = (f * (mstar + Mc) ** 2) ** (1 / 3)
    else:
        return None
    return Mc / M_JUP_IN_M_SUN


def gaia_check(ra, dec, tmag, radius=63.0):
    """Everything Gaia DR3 knows about the star and its neighbours (not light curves):
    distance, wobble (RUWE), radial-velocity swings, Gaia's own orbit solutions, mass, neighbours that leak into TESS pixels."""
    r = radius / 3600
    rows = gaia(f"""select source_id, ra, dec, phot_g_mean_mag, phot_rp_mean_mag, bp_rp, parallax, ruwe,
        rv_amplitude_robust, rv_nb_transits, radial_velocity, non_single_star, phot_variable_flag,
        DISTANCE(POINT('ICRS', ra, dec), POINT('ICRS', {ra}, {dec})) * 3600 as sep
        from gaiadr3.gaia_source where 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra}, {dec}, {r}))""")
    if not rows: return None
    tm = tmag if tmag else 12
    def cost(x):                       # nearest + similar brightness (TESS mag ~ Gaia RP)
        return (x["sep"] / 3) ** 2 + (((x["phot_rp_mean_mag"] or 25) - tm) / 0.6) ** 2
    tgt = min(rows, key=cost)
    sid = tgt["source_id"]
    extra = gaia(f"""select g.source_id, ap.mass_flame, n.nss_solution_type, n.period as nss_period, n.semi_amplitude_primary,
        n.eccentricity, n.a_thiele_innes, n.b_thiele_innes, n.f_thiele_innes, n.g_thiele_innes, n.parallax as nss_plx
        from gaiadr3.gaia_source g left join gaiadr3.astrophysical_parameters ap on ap.source_id = g.source_id
        left join gaiadr3.nss_two_body_orbit n on n.source_id = g.source_id where g.source_id = {sid}""")
    tgt["mass_flame"] = extra[0]["mass_flame"] if extra else None
    orbits = [dict(type=x["nss_solution_type"], P=x["nss_period"], K=x["semi_amplitude_primary"], e=x["eccentricity"],
                   A=x["a_thiele_innes"], B=x["b_thiele_innes"], F=x["f_thiele_innes"], G=x["g_thiele_innes"], plx=x["nss_plx"])
              for x in extra if x["nss_solution_type"]]
    uniq = {}
    for x in rows: uniq.setdefault(x["source_id"], x)
    plx = tgt["parallax"]
    abs_g = tgt["phot_g_mean_mag"] + 5 * math.log10(plx / 100) if plx and plx > 0 and tgt["phot_g_mean_mag"] else None
    mstar, msrc = (tgt["mass_flame"], "Gaia FLAME") if tgt["mass_flame"] else ((ms_mass(abs_g), "main-sequence estimate") if abs_g else (None, None))
    f_t = 10 ** (-0.4 * (tgt["phot_rp_mean_mag"] or tm))
    neigh = []
    for x in uniq.values():
        if x["source_id"] == sid or x["phot_rp_mean_mag"] is None: continue
        neigh.append(dict(sep=x["sep"], ra=x["ra"], dec=x["dec"], rp=x["phot_rp_mean_mag"], ratio=10 ** (-0.4 * x["phot_rp_mean_mag"]) / f_t))
    neigh.sort(key=lambda n: n["sep"])
    near = [n for n in neigh if n["sep"] < 42]          # ~2 TESS pixels: light lands in the same aperture
    tot = 1 + sum(n["ratio"] for n in near)
    return dict(source_id=sid, ra=tgt["ra"], dec=tgt["dec"], g=tgt["phot_g_mean_mag"], rp=tgt["phot_rp_mean_mag"], bp_rp=tgt["bp_rp"],
                dist=1000 / plx if plx and plx > 0 else None, abs_g=abs_g, ruwe=tgt["ruwe"], rv_amp=tgt["rv_amplitude_robust"],
                rv_n=tgt["rv_nb_transits"], rv=tgt["radial_velocity"], nss=int(tgt["non_single_star"] or 0),
                variable=tgt["phot_variable_flag"] == "VARIABLE", mstar=mstar, mstar_src=msrc,
                overlum=overluminous(abs_g, tgt["bp_rp"]), orbits=orbits, neighbours=neigh[:40],
                contam=1 - 1 / tot, max_blend=max([n["ratio"] / tot for n in near], default=0.0), n_near=len(near))


def gaia_vet(sig, g, info):
    """Turn Gaia facts into flags + score change for one transit signal. Returns (penalty, flags, note)."""
    if not g: return 0, [], ""
    flags, pen, notes = [], 0, []
    P = sig["period"]
    mstar = g["mstar"] or (max(0.1, (info.get("rstar") or 1) ** 1.25))
    for o in g["orbits"]:                                     # Gaia measured an orbit for this star
        mc = None
        if o["K"]:
            mc = companion_mass(mstar, P_days=o["P"], K_kms=o["K"], ecc=o["e"])
        elif o["A"] is not None and (o["plx"] or 0) > 0:
            mc = companion_mass(mstar, a1_au=thiele_innes_a0(o["A"], o["B"], o["F"], o["G"]) / o["plx"], P_days=o["P"])
        match = o["P"] and any(abs(o["P"] - P * m) / (P * m) < 0.02 for m in (1, 2, 0.5))
        if match and mc is not None:
            if mc < 13:
                notes.append(f"Gaia {o['type']} orbit at the same period: companion ~{mc:.1f} Jupiter masses (planet mass)")
                sig["mass_mj"] = mc
            elif mc < 80:
                flags.append(f"GAIA ORBIT: COMPANION {mc:.0f} MJ (BROWN DWARF)"); pen += 20
            else:
                flags.append(f"GAIA ORBIT: COMPANION IS A STAR ({mc * M_JUP_IN_M_SUN:.2f} Msun) (EB)"); pen += 60
        elif o["P"]:
            notes.append(f"Gaia {o['type']} orbit P={o['P']:.1f} d (another companion)")
            pen += 5
    if g["rv_amp"] and (g["rv_n"] or 0) >= 5 and not any("orbit at the same period" in n for n in notes):
        k13 = 28.43 * 13 * (P / 365.25) ** (-1 / 3) * mstar ** (-2 / 3) / 1000     # km/s for a 13 MJ companion
        if g["rv_amp"] > 2 * k13 + 3:
            flags.append(f"GAIA RV SWINGS {g['rv_amp']:.0f} km/s, TOO BIG FOR A PLANET (EB)"); pen += 30
    if g["ruwe"] and g["ruwe"] > 1.4 and not g["orbits"]:
        notes.append(f"RUWE {g['ruwe']:.1f}: the star wobbles or is double"); pen += 5
    if g["overlum"] is not None and g["overlum"] > 0.75:
        notes.append(f"{g['overlum']:.1f} mag brighter than one normal star of its colour (maybe two stars)"); pen += 5
    if g["max_blend"] >= sig["depth"] * 0.9:
        flags.append(f"NEIGHBOUR STAR BRIGHT ENOUGH TO FAKE THIS DIP ({g['n_near']} within 2 px)"); pen += 10
    return pen, flags, "; ".join(notes)


# ====================================================== pixel / picture scan ==
def sky_image(ra, dec, fov_deg=0.07, px=360, survey="CDS/P/DSS2/color"):
    """Real sky photo (DSS2 / PanSTARRS via CDS hips2fits), north up, east left."""
    from PIL import Image
    url = "https://alasky.cds.unistra.fr/hips-image-services/hips2fits?" + urllib.parse.urlencode(dict(
        hips=survey, width=px, height=px, fov=fov_deg, projection="TAN", coordsys="icrs", ra=ra, dec=dec, format="jpg"))
    with urllib.request.urlopen(url, timeout=60) as r:
        return np.asarray(Image.open(io.BytesIO(r.read())).convert("RGB"))


def get_pixels(tic, sectors):
    """TESS pixel images around the star: SPOC target-pixel file (2-min) or a full-frame-image cutout (TESScut)."""
    import lightkurve as lk
    want = [int(s[1:]) for s in sectors]
    sr = retry(lambda: lk.search_targetpixelfile(f"TIC {tic}", mission="TESS", author="SPOC"))
    pick = None
    if len(sr):
        tab = sr.table
        cand = [i for i in range(len(sr)) if abs(float(tab["exptime"][i]) - 120) < 1]
        cand.sort(key=lambda i: (int(str(tab["mission"][i]).split()[-1]) not in want, -int(str(tab["mission"][i]).split()[-1])))
        if cand: pick = sr[cand[0]]
    if pick is not None:
        return retry(lambda: pick.download(download_dir=CACHE, quality_bitmask="default")), "SPOC 2-min pixels"
    sc = retry(lambda: lk.search_tesscut(f"TIC {tic}"))
    if not len(sc): return None, None
    tab = sc.table
    order = sorted(range(len(sc)), key=lambda i: (int(str(tab["mission"][i]).split()[-1]) not in want, -int(str(tab["mission"][i]).split()[-1])))
    return retry(lambda: sc[order[0]].download(cutout_size=11, download_dir=CACHE)), "full-frame-image cutout"


def pixel_check(tic, sig, g, sectors):
    """Which pixel does the light disappear from? Difference image (out-of-transit minus in-transit), centroid
    compared with the target's position (and every Gaia neighbour). Returns dict with verdict + picture."""
    tpf, kind = get_pixels(tic, sectors)
    if tpf is None: return None
    P, T0, D = sig["period"], sig["t0"], sig["duration_h"] / 24
    tm = np.asarray(tpf.time.value, float); cube = np.asarray(tpf.flux.value, float)
    ok = np.isfinite(tm) & np.all(np.isfinite(cube.reshape(len(tm), -1)), axis=1)
    tm, cube = tm[ok], cube[ok]
    ph = ((tm - T0 + 0.5 * P) % P) - 0.5 * P; ep = np.round((tm - T0) / P)
    diffs, oots = [], []
    for e in np.unique(ep):                              # local before/after vs during, per transit (kills slow drifts)
        s = ep == e
        it = s & (np.abs(ph) < 0.35 * D)
        oo = s & (np.abs(ph) > 0.75 * D) & (np.abs(ph) < 0.75 * D + max(D, 2 / 24))
        if it.sum() < 3 or oo.sum() < 6: continue
        o = np.median(cube[oo], 0); diffs.append(o - np.median(cube[it], 0)); oots.append(o)
    if len(diffs) < 2: return dict(verdict="NO TRANSITS IN PIXEL DATA", kind=kind)
    diffs = np.array(diffs); dm = diffs.mean(0); om = np.mean(oots, 0)
    om = om - np.percentile(om, 20)                       # remove sky level (FFI cutouts are not background-subtracted)
    de = diffs.std(0) / math.sqrt(len(diffs)) + 1e-9
    snr_map = dm / de
    ny, nx = dm.shape; yy, xx = np.indices(dm.shape)

    def centroid(img, near=None, rad=2.5):
        w = np.clip(img, 0, None)
        if near is not None: w = w * (np.hypot(xx - near[0], yy - near[1]) <= rad)
        s = w.sum()
        return ((xx * w).sum() / s, (yy * w).sum() / s) if s > 0 else (np.nan, np.nan)

    py, px_ = np.unravel_index(np.argmax(dm), dm.shape)
    cdiff = centroid(dm, (px_, py)); coot = centroid(om)
    # where Gaia says each star lands on the detector; shift so predicted light centre matches the measured one
    wcs = tpf.wcs
    stars = [dict(ra=g["ra"], dec=g["dec"], rp=g["rp"] or 12, target=True)] if g else [dict(ra=tpf.ra, dec=tpf.dec, rp=12, target=True)]
    if g: stars += [dict(ra=n["ra"], dec=n["dec"], rp=n["rp"], target=False) for n in g["neighbours"]]
    for s_ in stars:
        x, y = wcs.world_to_pixel_values(s_["ra"], s_["dec"]); s_["x"], s_["y"] = float(x), float(y)
    inside = [s_ for s_ in stars if -1 <= s_["x"] <= nx and -1 <= s_["y"] <= ny]
    w = np.array([10 ** (-0.4 * s_["rp"]) for s_ in inside]); pxs = np.array([[s_["x"], s_["y"]] for s_ in inside])
    bias = np.array(coot) - (w[:, None] * pxs).sum(0) / w.sum() if len(inside) and np.all(np.isfinite(coot)) else np.zeros(2)
    if np.hypot(*bias) > 1.5: bias = np.zeros(2)          # wcs/centroid disagree a lot -> do not trust the shift
    for s_ in stars: s_["x"] += bias[0]; s_["y"] += bias[1]
    tgt = stars[0]
    per = np.array([centroid(d, (px_, py)) for d in diffs])
    per = per[np.all(np.isfinite(per), axis=1)]
    sig_px = float(np.hypot(*(per.std(0) / math.sqrt(max(len(per), 1))))) if len(per) > 2 else 0.5
    sig_px = math.hypot(sig_px, 0.1)                       # + systematic floor
    off_px = float(np.hypot(cdiff[0] - tgt["x"], cdiff[1] - tgt["y"]))
    peak_snr = float(snr_map.max())
    best = min(stars, key=lambda s_: math.hypot(cdiff[0] - s_["x"], cdiff[1] - s_["y"]))
    if peak_snr < 4 or not np.isfinite(off_px):
        verdict = "TOO WEAK IN PIXELS"
    elif off_px > max(3 * sig_px, 0.5):
        verdict = "OFF TARGET" if not best["target"] else "UNCLEAR"
    elif off_px < max(3 * sig_px, 0.35):
        verdict = "ON TARGET"
    else:
        verdict = "UNCLEAR"
    res = dict(verdict=verdict, kind=kind, sector=int(tpf.sector), ntr=len(diffs), offset_arcsec=off_px * 21.0, sigma_arcsec=sig_px * 21.0,
               peak_snr=peak_snr, source=("target" if best["target"] else f"neighbour RP {best['rp']:.1f}, {math.hypot(best['x'] - tgt['x'], best['y'] - tgt['y']) * 21:.0f}\" away"))
    res["img"] = pixel_plot(tic, om, dm, snr_map, cdiff, stars, g, res)
    del tpf
    return res


def pixel_plot(tic, om, dm, snr_map, cdiff, stars, g, res):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    has_sky = g is not None
    sky = None
    if has_sky:
        try: sky = sky_image(g["ra"], g["dec"])
        except Exception: sky = None
    n = 3 if sky is not None else 2
    fig, ax = plt.subplots(1, n, figsize=(5 * n, 4.4), facecolor="#0b0f17")
    for x in ax:
        x.set_facecolor("#0b0f17"); x.tick_params(colors="#aab4c3", labelsize=7)
        for sp in x.spines.values(): sp.set_color("#2a3344")
    ax[0].imshow(np.sqrt(np.clip(om, 0, None)), origin="lower", cmap="gray")
    ax[0].set_title(f"TESS pixels (S{res['sector']}, {res['kind']})", color="w", fontsize=9)
    lim = np.nanpercentile(np.abs(dm), 99.5) or 1
    ax[1].imshow(dm, origin="lower", cmap="inferno", vmin=-0.2 * lim, vmax=lim)
    ax[1].set_title(f"where the light dropped · {res['verdict']} ({res['offset_arcsec']:.1f}\" ± {res['sigma_arcsec']:.1f}\")", color="w", fontsize=9)
    for a_ in ax[:2]:
        for s_ in stars:
            if not s_["target"] and s_["rp"] < (stars[0]["rp"] + 6):
                a_.plot(s_["x"], s_["y"], "o", mfc="none", mec="#6fd3ff", ms=max(3, 12 - (s_["rp"] - stars[0]["rp"]) * 1.5), mew=.8)
        a_.plot(stars[0]["x"], stars[0]["y"], "+", color="#5cff8a", ms=16, mew=1.6)
        a_.set_xlim(-0.5, om.shape[1] - 0.5); a_.set_ylim(-0.5, om.shape[0] - 0.5)
    ax[1].plot(cdiff[0], cdiff[1], "x", color="#ff4d4d", ms=12, mew=2)
    if sky is not None:
        h, w_ = sky.shape[:2]; scale = 0.07 * 3600 / w_          # arcsec per pixel
        ax[2].imshow(sky)
        cosd = math.cos(math.radians(g["dec"]))
        for nb in g["neighbours"]:
            if nb["rp"] < (g["rp"] or 12) + 6:
                x = w_ / 2 - (nb["ra"] - g["ra"]) * cosd * 3600 / scale; y = h / 2 - (nb["dec"] - g["dec"]) * 3600 / scale
                ax[2].plot(x, y, "o", mfc="none", mec="#6fd3ff", ms=9, mew=.8)
        ax[2].plot(w_ / 2, h / 2, "+", color="#5cff8a", ms=18, mew=1.6)
        r = 21 * 1.5 / scale
        ax[2].add_patch(plt.Circle((w_ / 2, h / 2), r, fill=False, ec="#ffc44d", lw=.8, ls="--"))
        ax[2].set_xlim(0, w_); ax[2].set_ylim(h, 0)
        ax[2].set_title("sky photo (DSS2) · dashed = 1.5 TESS pixels", color="w", fontsize=9)
    fig.suptitle(f"TIC {tic} · green + = target · blue o = Gaia neighbours · red x = centre of the dip", color="#aab4c3", fontsize=8, y=0.02)
    fig.tight_layout(rect=(0, 0.04, 1, 1)); buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=78, facecolor=fig.get_facecolor()); plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def label_for(score, src, disp, mult, flags, variable=False):
    if src == "CONFIRMED":
        return "KNOWN PLANET" if mult == 1 else "KNOWN PLANET (ALIAS)"
    if src in ("TOI", "KOI"):
        if disp and "FALSE" in disp.upper():
            return "KNOWN FALSE POSITIVE"
        return "KNOWN CANDIDATE" if mult == 1 else "KNOWN CANDIDATE (ALIAS)"
    if any("OFF TARGET" in f for f in flags):
        return "OFF-TARGET (NEIGHBOUR STAR)"
    if variable or any("VARIABLE" in f for f in flags):
        return "VARIABLE STAR"
    if any("TOO BIG" in f or "COMPANION IS A STAR" in f or "RV SWINGS" in f for f in flags) or (any("EB" in f for f in flags) and score >= 25):
        return "ECLIPSING BINARY?"
    if score >= 70:
        return "NEW CANDIDATE"
    return "FALSE ALARM"


def plot(sig, flat, tic, label):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    P, T0 = sig["period"], sig["t0"]
    t, f = sig["t"], sig["f"]
    ph = ((t - T0 + 0.5 * P) % P) / P - 0.5
    fig, ax = plt.subplots(1, 3, figsize=(15, 3.6), facecolor="#0b0f17")
    for x in ax:
        x.set_facecolor("#0b0f17"); x.tick_params(colors="#aab4c3", labelsize=8)
        for sp in x.spines.values(): sp.set_color("#2a3344")
    ax[0].plot(t, f, ",", color="#8fb3ff", alpha=.6); ax[0].set_title(f"TIC {tic} — light curve", color="w", fontsize=10)
    ax[1].plot(sig["periods"], sig["power"], color="#ffc44d", lw=.7); ax[1].axvline(P, color="#ff5c5c", lw=1, alpha=.7)
    ax[1].set_xscale("log"); ax[1].set_title(f"search: best period {P:.4f} d", color="w", fontsize=10)
    win = min(0.5, 3 * sig["duration_h"] / 24 / P)
    m = np.abs(ph) < win
    ax[2].plot(ph[m] * P * 24, f[m], ".", ms=1.5, color="#8fb3ff", alpha=.5)
    if m.sum() > 30:
        bins = np.linspace(-win * P * 24, win * P * 24, 60); idx = np.digitize(ph[m] * P * 24, bins)
        bf = [np.nanmedian(f[m][idx == k]) if (idx == k).any() else np.nan for k in range(1, len(bins))]
        ax[2].plot((bins[1:] + bins[:-1]) / 2, bf, color="#ff5c5c", lw=1.6)
    ax[2].set_title(f"folded: depth {sig['depth'] * 1e6:.0f} ppm · {label}", color="w", fontsize=10); ax[2].set_xlabel("hours from mid-transit", color="#aab4c3", fontsize=8)
    fig.tight_layout(); buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=80, facecolor=fig.get_facecolor()); plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def hunt_one(tic, a):
    con = db()
    try:
        lc, secs = get_lightcurve(tic, a.max_sectors)
        if lc is None or len(lc) < 500:
            con.execute("INSERT OR REPLACE INTO stars (tic, status, scanned_at) VALUES (?, 'NO DATA', datetime('now'))", (tic,)); con.commit()
            return tic, "no data", []
        info = star_info(tic, lc)
        g = None
        if not a.no_gaia and info.get("ra") is not None:
            try: g = retry(lambda: gaia_check(info["ra"], info["dec"], info["tmag"]), tries=2)
            except Exception: g = None
            if g and g["dist"] and not info["dist"]: info["dist"] = g["dist"]
        sigs, flat = search(lc, a)
        out, npix, rows_out = [], 0, []
        ps = sorted(x["period"] for x in sigs if x["snr"] >= a.min_snr)
        variable = any(abs(ps[i + 1] - ps[i]) / ps[i] < 0.15 and ps[i] < 3 for i in range(len(ps) - 1))   # several close short periods
        for s in sigs:
            score, flags = vet(s, info, a)
            pen, gflags, note = gaia_vet(s, g, info)
            score = max(0.0, score - pen); flags += gflags
            src, name, disp, mult = crossmatch(con, tic, info, s["period"])
            label = label_for(score, src, disp, mult, flags, variable and not src)
            if s["snr"] < a.min_snr and label == "FALSE ALARM":
                continue
            pix = None
            if (not a.no_pixels and npix < a.pixel_max and s["snr"] >= a.min_snr
                    and label in ("NEW CANDIDATE", "ECLIPSING BINARY?", "KNOWN PLANET", "KNOWN CANDIDATE")):
                npix += 1
                try: pix = pixel_check(tic, s, g, secs)
                except Exception as ex: pix = dict(verdict=f"PIXEL CHECK FAILED ({type(ex).__name__})")
                v = (pix or {}).get("verdict", "")
                if v == "OFF TARGET":
                    flags.append(f"OFF TARGET: THE DIP COMES FROM A {pix['source'].upper()}"); score = max(0.0, score - 50)
                elif v == "ON TARGET" and any(f.startswith("NEIGHBOUR STAR") for f in flags):
                    flags = [f for f in flags if not f.startswith("NEIGHBOUR STAR")]; score = min(100.0, score + 10)
                label = label_for(score, src, disp, mult, flags, variable and not src)
            img = plot(s, flat, tic, label)
            rows_out.append((tic, s["n"], s["period"], s["t0"], s["duration_h"], s["depth"] * 1e6, s["snr"], s["ntransits"], s["rp"],
                         s["oe"], s["sec"], score, label, (f"{name} ({src}{'' if mult in (None, 1) else f', x{mult:g}'})" if src else (name or "")),
                         "; ".join(flags), img, (pix or {}).get("verdict"), (pix or {}).get("offset_arcsec"), (pix or {}).get("sigma_arcsec"),
                         (pix or {}).get("img"), note))
            out.append((label, s["period"], s["rp"], score, (pix or {}).get("verdict"), note))
        con.execute("DELETE FROM signals WHERE tic=?", (tic,))
        con.executemany("""INSERT INTO signals (tic,n,period,t0,duration_h,depth_ppm,snr,ntransits,rp_earth,odd_even_sigma,
                         secondary_sigma,score,label,match,flags,plot,found_at,pix_verdict,pix_offset,pix_sigma,pix_plot,gaia_note)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'),?,?,?,?,?)""", rows_out)
        gj = None
        if g:
            gj = json.dumps({k: v for k, v in g.items() if k != "neighbours"} | {"neighbours": g["neighbours"][:12]})
        con.execute("""INSERT OR REPLACE INTO stars (tic,ra,dec,dist_pc,tmag,teff,rstar,sectors,npts,scanned_at,status,gaia)
                       VALUES (?,?,?,?,?,?,?,?,?,datetime('now'),'SCANNED',?)""",
                    (tic, info["ra"], info["dec"], info["dist"], info["tmag"], info["teff"], info["rstar"], ",".join(secs), len(lc), gj))
        con.commit()
        if not a.keep_cache:
            import shutil, glob
            shutil.rmtree(os.path.join(CACHE, "mastDownload"), ignore_errors=True)
            for f_ in glob.glob(os.path.join(CACHE, "*astrocut*")) + glob.glob(os.path.join(CACHE, "tesscut*")):
                try: os.remove(f_) if os.path.isfile(f_) else shutil.rmtree(f_, ignore_errors=True)
                except Exception: pass
        return tic, f"{len(secs)} sectors" + (f", Gaia {g['source_id']}" if g else ""), out
    except Exception as ex:
        return tic, f"error: {ex}", []
    finally:
        con.close()


def sector_targets(sector, limit, tmag_max):
    from astroquery.mast import Observations
    obs = Observations.query_criteria(obs_collection="TESS", dataproduct_type="timeseries", sequence_number=sector,
                                      provenance_name="SPOC")
    tics = sorted({tic_num(x) for x in obs["target_name"] if tic_num(x)})
    print(f"sector {sector}: {len(tics):,} stars watched at 2-min cadence")
    rng = np.random.default_rng(sector)
    rng.shuffle(tics)
    return tics[:limit]


def cmd_hunt(a):
    con = db()
    if con.execute("select count(*) from known").fetchone()[0] == 0:
        print("no catalogue yet -> running sync first"); cmd_sync(a)
    tics = []
    if a.tic: tics += [tic_num(x) for x in a.tic]
    if a.targets: tics += [tic_num(l) for l in open(a.targets) if tic_num(l)]
    if a.sector: tics += sector_targets(a.sector, a.limit, a.tmag_max)
    if a.skip_done:
        done = {r[0] for r in con.execute("select tic from stars where status='SCANNED'")}
        tics = [t for t in tics if t not in done]
    print(f"hunting {len(tics)} stars ...")
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for i, (tic, msg, out) in enumerate(ex.map(hunt_one, tics, [a] * len(tics)), 1):
            tags = ", ".join(f"{l} P={p:.3f}d R={r:.1f}Re" + (f" [pixels: {pv}]" if pv else "") + (f" [{nt}]" if nt else "")
                             for l, p, r, s, pv, nt in out) or "nothing"
            print(f"[{i}/{len(tics)}] TIC {tic}: {msg} -> {tags}")
    print(f"done in {time.time() - t0:.0f}s. Run: python skysweep.py report")


# ================================================================ wobble ====
def cmd_wobble(a):
    """Planets found by how much their star moves, not by light dips: Gaia DR3 measured the orbits of ~440,000 stars
    (sky position wobble = astrometric, line-of-sight speed = spectroscopic). Small orbit around a normal star = small companion."""
    con = db()
    if con.execute("select count(*) from known").fetchone()[0] == 0:
        print("no catalogue yet -> running sync first"); cmd_sync(a)
    plx_min = 1000 / a.max_dist
    print(f"Gaia DR3 orbits of stars within {a.max_dist:.0f} pc ...", flush=True)
    t0 = time.time()
    cols = "source_id, nss_solution_type, period, eccentricity, significance, a_thiele_innes, b_thiele_innes, f_thiele_innes, g_thiele_innes, semi_amplitude_primary, parallax as nplx"
    astro = retry(lambda: gaia(f"select {cols} from gaiadr3.nss_two_body_orbit where parallax > {plx_min} and a_thiele_innes is not null"), tries=3)
    # spectroscopic-only orbits: keep those whose mass function could be planet/brown-dwarf sized (K^3 P small)
    spec = retry(lambda: gaia(f"select {cols} from gaiadr3.nss_two_body_orbit where a_thiele_innes is null and semi_amplitude_primary is not null "
                              f"and power(semi_amplitude_primary, 3) * period < 1000"), tries=3)
    pre = []
    for r in astro + spec:                         # cheap cut: even around the lightest possible star, is it small enough?
        if not r["period"]: continue
        if r["a_thiele_innes"] is not None:
            if not r["nplx"]: continue
            lo = companion_mass(0.08, a1_au=thiele_innes_a0(r["a_thiele_innes"], r["b_thiele_innes"], r["f_thiele_innes"], r["g_thiele_innes"]) / r["nplx"], P_days=r["period"])
        else:
            lo = companion_mass(0.08, P_days=r["period"], K_kms=r["semi_amplitude_primary"], ecc=r["eccentricity"])
        if lo is not None and lo <= a.max_mj: pre.append(r)
    star = {}
    ids = sorted({r["source_id"] for r in pre})
    for i in range(0, len(ids), 1500):             # star data (position, brightness, colour, mass) for the survivors
        chunk = ",".join(ids[i:i + 1500])
        for g in retry(lambda: gaia(f"""select g.source_id, g.ra, g.dec, g.parallax, g.phot_g_mean_mag, g.bp_rp, g.ruwe, ap.mass_flame
                from gaiadr3.gaia_source g left join gaiadr3.astrophysical_parameters ap on ap.source_id = g.source_id
                where g.source_id in ({chunk}) and g.parallax > {plx_min}"""), tries=3):
            star[g["source_id"]] = g
    rows = [dict(r, **star[r["source_id"]]) for r in pre if r["source_id"] in star]
    print(f"{len(astro) + len(spec):,} orbits checked, {len(rows):,} worth a closer look ({time.time() - t0:.0f}s)")
    keep = []
    for r in rows:
        plx = r["nplx"] or r["parallax"]
        if not plx or plx <= 0 or not r["period"] or not r["phot_g_mean_mag"]: continue
        abs_g = r["phot_g_mean_mag"] + 5 * math.log10(plx / 100)
        mstar, msrc = (r["mass_flame"], "Gaia FLAME") if r["mass_flame"] else (ms_mass(abs_g), "main-sequence estimate")
        if r["a_thiele_innes"] is not None:
            a0 = thiele_innes_a0(r["a_thiele_innes"], r["b_thiele_innes"], r["f_thiele_innes"], r["g_thiele_innes"])
            mc = companion_mass(mstar, a1_au=a0 / plx, P_days=r["period"]); kind = "true mass"
        else:
            a0 = None
            mc = companion_mass(mstar, P_days=r["period"], K_kms=r["semi_amplitude_primary"], ecc=r["eccentricity"]); kind = "minimum mass"
        if mc is None or mc > a.max_mj: continue
        flags = [kind]
        ol = overluminous(abs_g, r["bp_rp"])
        if ol is not None and ol > 0.75: flags.append(f"{ol:.1f} mag brighter than a single star of its colour: may be two stars (mass underestimated)")
        if "Validated" in (r["nss_solution_type"] or ""): flags.append("Gaia team validated with outside RV data")
        if (r["ruwe"] or 0) > 10: flags.append(f"RUWE {r['ruwe']:.0f}")
        keep.append(dict(r, plx=plx, mstar=mstar, msrc=msrc, a0=a0, mc=mc, flags=flags))
    print(f"{len(keep)} stars with a companion under {a.max_mj:g} Jupiter masses")
    con.execute("DELETE FROM wobbles")
    counts = {}
    for k in sorted(keep, key=lambda x: x["mc"]):
        d = 60 / 3600; cd = max(0.05, math.cos(math.radians(k["dec"])))
        near = con.execute("""select name, period, source from known where source='CONFIRMED' and ra between ? and ? and dec between ? and ?""",
                           (k["ra"] - d / cd, k["ra"] + d / cd, k["dec"] - d, k["dec"] + d)).fetchall()
        hit = [n for n in near if n[1] and abs(n[1] - k["period"]) / k["period"] < 0.3]
        if hit:
            label, match = "KNOWN PLANET", hit[0][0]
        elif near:
            label, match = "KNOWN PLANET HOST (NEW COMPANION?)", ", ".join(sorted({n[0] for n in near}))[:120]
        else:
            label = "GAIA PLANET-MASS CANDIDATE" if k["mc"] < 13 else "GAIA BROWN-DWARF CANDIDATE"
            match = ""
        counts[label] = counts.get(label, 0) + 1
        con.execute("INSERT OR REPLACE INTO wobbles VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'))",
                    (int(k["source_id"]), k["ra"], k["dec"], 1000 / k["plx"], k["phot_g_mean_mag"], k["bp_rp"], k["mstar"], k["msrc"],
                     k["period"], k["eccentricity"], k["a0"], (k["a0"] / k["plx"]) if k["a0"] else None, k["mc"],
                     k["nss_solution_type"], k["significance"], k["ruwe"], label, match, "; ".join(k["flags"])))
        print(f"  Gaia DR3 {k['source_id']}: {k['mc']:5.1f} MJ ({k['flags'][0]}) P={k['period']:7.1f} d  {1000 / k['plx']:5.1f} pc  "
              f"star {k['mstar']:.2f} Msun  -> {label}{(' = ' + match) if match else ''}")
    con.commit()
    print("summary:", ", ".join(f"{v} {k}" for k, v in counts.items()))
    print("Run: python skysweep.py report")


# ================================================================ report ====
def cmd_report(a):
    """Editorial data report: light page, Geist type, findings up top, black chart panels (streamgraph, 3D map, wobble plot)."""
    import html as H
    con = db()
    sel = "select s.*, st.ra, st.dec, st.dist_pc, st.tmag, st.teff, st.rstar, st.gaia from signals s join stars st on st.tic=s.tic"
    order = """ order by case s.label when 'NEW CANDIDATE' then 0 when 'ECLIPSING BINARY?' then 2 when 'OFF-TARGET (NEIGHBOUR STAR)' then 2
               when 'KNOWN CANDIDATE' then 3 when 'KNOWN PLANET' then 4 else 5 end, s.score desc"""
    cols = [d[0] for d in con.execute(sel + " limit 0").description]
    sig = [dict(zip(cols, r)) for r in con.execute(sel + order).fetchall()]
    wcols = [d[0] for d in con.execute("select * from wobbles limit 0").description]
    wob = [dict(zip(wcols, r)) for r in con.execute("select * from wobbles order by mc_mj").fetchall()]
    nstars = con.execute("select count(*) from stars where status='SCANNED'").fetchone()[0]
    known = con.execute("select source, name, ra, dec, dist_pc, rp_earth, period, disposition, method, year, facility from known where ra is not null").fetchall()
    nknown = con.execute("select count(*) from known").fetchone()[0]
    cnt = lambda lab: sum(1 for s in sig if s["label"] == lab)
    n_new, n_kp = cnt("NEW CANDIDATE"), sum(1 for s in sig if s["label"].startswith("KNOWN PLANET"))
    n_var, n_eb = cnt("VARIABLE STAR"), cnt("ECLIPSING BINARY?") + cnt("OFF-TARGET (NEIGHBOUR STAR)")
    n_on = sum(1 for s in sig if s.get("pix_verdict") == "ON TARGET"); n_pix = sum(1 for s in sig if s.get("pix_verdict"))
    w_pl = sum(1 for w in wob if w["label"] == "GAIA PLANET-MASS CANDIDATE"); w_bd = sum(1 for w in wob if w["label"] == "GAIA BROWN-DWARF CANDIDATE")
    w_kn = sum(1 for w in wob if w["label"] == "KNOWN PLANET")

    # ---- streamgraph data: every confirmed planet by discovery year and method
    def layer(method, fac):
        f = (fac or "").lower()
        if method == "Transit":
            if "k2" in f: return "Transit · K2"
            if "kepler" in f: return "Transit · Kepler"
            if "transiting exoplanet survey" in f or "tess" in f: return "Transit · TESS"
            if any(k in f for k in ("corot", "spitzer", "hubble", "james webb", "cheops")): return "Transit · other space"
            return "Transit · ground surveys"
        if method == "Radial Velocity":
            if any(k in f for k in ("la silla", "european southern", "paranal", "haute-provence", "calar alto", "roque")): return "Radial velocity · Europe"
            if any(k in f for k in ("keck", "lick", "mcdonald", "hobby", "apache", "lowell", "mount wilson")): return "Radial velocity · US"
            return "Radial velocity · other"
        return {"Microlensing": "Microlensing", "Imaging": "Direct imaging", "Astrometry": "Astrometry"}.get(method, "Timing & other")
    order_k = ["Transit · ground surveys", "Transit · Kepler", "Transit · K2", "Transit · TESS", "Transit · other space",
               "Radial velocity · Europe", "Radial velocity · US", "Radial velocity · other", "Microlensing", "Direct imaging", "Astrometry", "Timing & other"]
    yrs = list(range(1992, max([r[9] or 1992 for r in known] + [1993]) + 1))
    stream = {g: [0] * len(yrs) for g in order_k}
    for r in known:
        if r[0] != "CONFIRMED" or not r[9] or r[9] < 1992: continue
        stream[layer(r[8], r[10])][r[9] - 1992] += 1
    stream_rows = [dict(year=y, **{k: v[i] for k, v in stream.items()}) for i, y in enumerate(yrs)]

    # ---- 3D map (log distance), wobble scatter
    def pts(rows):
        xs, ys, zs, tx = [], [], [], []
        for ra, dec, dist, txt in rows:
            if ra is None or dec is None: continue
            d = math.log10(max(dist or 300, 1.0))
            xs.append(round(d * math.cos(math.radians(dec)) * math.cos(math.radians(ra)), 4))
            ys.append(round(d * math.cos(math.radians(dec)) * math.sin(math.radians(ra)), 4))
            zs.append(round(d * math.sin(math.radians(dec)), 4)); tx.append(txt)
        return dict(x=xs, y=ys, z=zs, text=tx)
    layers = [(pts([(r[2], r[3], r[4], f"{r[1]} · {r[6] or 0:.2f} d") for r in known if r[0] == "CONFIRMED"]), "Confirmed planets", "#e8b9a3", 1.4),
              (pts([(r[2], r[3], r[4], f"{r[1]} · {r[7]}") for r in known if r[0] == "TOI"]), "TESS candidates", "#5b6577", 1.1),
              (pts([(w["ra"], w["dec"], w["dist_pc"], f"Gaia DR3 {w['source_id']} · {w['mc_mj']:.1f} MJ") for w in wob]), "Gaia wobble companions", "#b05c8c", 3.5),
              (pts([(s["ra"], s["dec"], s["dist_pc"], f"TIC {s['tic']} · {s['label']}") for s in sig if s["label"] != "NEW CANDIDATE"]), "Our signals", "#f5a623", 5),
              (pts([(s["ra"], s["dec"], s["dist_pc"], f"TIC {s['tic']} · NEW · {s['rp_earth']:.1f} Re") for s in sig if s["label"] == "NEW CANDIDATE"]), "New candidates", "#ff4d2e", 9)]
    map_traces = [dict(type="scatter3d", mode="markers", name=nm, hoverinfo="text", marker=dict(size=sz, color=c, opacity=.9), **p) for p, nm, c, sz in layers]
    wcol = {"GAIA PLANET-MASS CANDIDATE": "#e07a4f", "GAIA BROWN-DWARF CANDIDATE": "#4c6fbf", "KNOWN PLANET": "#3e9c7a", "KNOWN PLANET HOST (NEW COMPANION?)": "#d6b656"}
    wob_traces = []
    for lab, c in wcol.items():
        ws = [w for w in wob if w["label"] == lab]
        if ws:
            wob_traces.append(dict(type="scatter", mode="markers", name=lab.title().replace("Gaia", "Gaia").replace("(New Companion?)", "· new companion?"),
                                   x=[round(w["period_d"], 2) for w in ws], y=[round(w["mc_mj"], 2) for w in ws],
                                   text=[f"Gaia DR3 {w['source_id']}<br>{w['mc_mj']:.1f} MJ · {w['period_d']:.1f} d · {w['dist_pc']:.0f} pc" + (f"<br>{H.escape(w['match'])}" if w["match"] else "") for w in ws],
                                   hoverinfo="text", marker=dict(size=[7 if "minimum" not in (w["flags"] or "") else 5 for w in ws], color=c,
                                   symbol=["circle" if "true mass" in (w["flags"] or "") else "circle-open" for w in ws], line=dict(width=1.2, color=c))))

    # ---- findings (written from the data)
    bullets = [
        (f"{n_kp} known planet{'s' if n_kp != 1 else ''} recovered blind.",
         f"Periods and sizes matched NASA's catalogue without being told where to look. {n_on} of {n_pix} pixel checks put the dip on the target star." if n_pix else
         "Periods and sizes matched NASA's catalogue without being told where to look."),
        (f"{n_new} new candidate{'s' if n_new != 1 else ''} survived vetting." if n_new else "Nothing new survived vetting yet.",
         f"{n_var} signals were variable stars and {n_eb} eclipsing or blended binaries: the filters doing their job." if (n_var or n_eb) else "Scan more stars to widen the net."),
        (f"Gaia's wobble data holds {w_pl} planet-mass companions not on NASA's list." if wob else "Wobble hunt not run yet.",
         f"{w_kn} known planets came back from Gaia orbits alone, plus {w_bd} brown-dwarf-mass companions. All need radial-velocity follow-up." if wob else
         "Run `skysweep.py wobble` to scan Gaia DR3 orbits."),
        (f"{nknown:,} known worlds on file.", "Every signal is checked against NASA's confirmed planets, TESS TOIs and Kepler KOIs before it is called new."),
    ]
    lede = ("No single method finds every planet." if True else "")

    # ---- signal rows
    pill = {"NEW CANDIDATE": "new", "ECLIPSING BINARY?": "warn", "OFF-TARGET (NEIGHBOUR STAR)": "warn", "KNOWN PLANET": "known",
            "KNOWN CANDIDATE": "cand", "VARIABLE STAR": "muted", "FALSE ALARM": "muted"}
    def gaia_bits(gj):
        if not gj: return []
        g = json.loads(gj); b = [f"Gaia DR3 {g['source_id']}"]
        if g.get("dist"): b.append(f"{g['dist']:.0f} pc")
        if g.get("mstar"): b.append(f"{g['mstar']:.2f} M☉")
        if g.get("ruwe"): b.append(f"RUWE {g['ruwe']:.2f}")
        if g.get("rv_amp"): b.append(f"RV swing {g['rv_amp']:.1f} km/s")
        for o in g.get("orbits") or []: b.append(f"Gaia {o['type']} orbit P={o['P']:.2f} d")
        b.append(f"{g.get('n_near', 0)} neighbours ≤2 px")
        return b
    rows = []
    for s in sig:
        cls = pill.get(s["label"], "muted")
        facts = [f"{s['ntransits']} transits", f"duration {s['duration_h']:.2f} h", f"odd/even {s['odd_even_sigma']:.1f}σ",
                 f"secondary {s['secondary_sigma']:.1f}σ", f"Tmag {s['tmag'] or 0:.1f}", f"Teff {s['teff'] or 0:.0f} K", f"R★ {s['rstar'] or 0:.2f} R☉"]
        pix = ""
        if s.get("pix_verdict"):
            pix = f"""<div class=sub><b>Pixel check</b><span class="pill {'known' if s['pix_verdict'] == 'ON TARGET' else 'warn'}">{H.escape(s['pix_verdict'])}</span>
            {f"<span class=mono>dip centre {s['pix_offset']:.1f}″ from the star ± {s['pix_sigma']:.1f}″</span>" if s.get('pix_offset') is not None else ''}</div>
            {f'<figure class=panel><img loading=lazy alt="TESS pixel images, difference image and sky photo" src="data:image/png;base64,{s["pix_plot"]}"></figure>' if s.get('pix_plot') else ''}"""
        rows.append(f"""<details class=row><summary>
          <span class="pill {cls}">{H.escape(s['label'].title())}</span>
          <span class=tic>TIC {s['tic']}</span>
          <span class=num>{s['period']:.4f}<small> d</small></span>
          <span class=num>{s['rp_earth']:.1f}<small> R⊕</small></span>
          <span class="num hide-s">{s['snr']:.0f}<small> SNR</small></span>
          <span class="match hide-s">{H.escape(s['match'] or '')}</span></summary>
          <div class=body>
            <p class=mono>{' · '.join(facts)} · <a href="https://exofop.ipac.caltech.edu/tess/target.php?id={s['tic']}" target=_blank rel=noopener>ExoFOP ↗</a></p>
            {f"<p class=flag>{H.escape(s['flags'])}</p>" if s['flags'] else ''}
            {f"<p><b>Other factors.</b> {H.escape(s['gaia_note'])}</p>" if s.get('gaia_note') else ''}
            {f"<p class=mono>{' · '.join(H.escape(x) for x in gaia_bits(s.get('gaia')))}</p>" if s.get('gaia') else ''}
            <figure class=panel><img loading=lazy alt="light curve, period search and folded transit" src="data:image/png;base64,{s['plot']}"></figure>
            {pix}
          </div></details>""")
    wrows = "".join(
        f"<tr><td><span class=\"pill {'new' if w['label'].startswith('GAIA PLANET') else 'cand' if w['label'].startswith('GAIA BROWN') else 'known' if w['label'] == 'KNOWN PLANET' else 'warn'}\">"
        f"{H.escape(w['label'].replace('GAIA ', '').title())}</span></td>"
        f"<td><a target=_blank rel=noopener href='https://simbad.cds.unistra.fr/simbad/sim-id?Ident=Gaia+DR3+{w['source_id']}'>Gaia DR3 {w['source_id']}</a></td>"
        f"<td class=r>{w['mc_mj']:.1f}</td><td class=r>{w['period_d']:.{1 if w['period_d'] < 10 else 0}f}</td><td class=r>{w['dist_pc']:.1f}</td>"
        f"<td class=r>{w['mstar']:.2f}</td><td>{H.escape(w['sol_type'] or '')}</td><td>{H.escape(w['match'] or '')}</td><td class=note>{H.escape(w['flags'] or '')}</td></tr>"
        for w in sorted(wob, key=lambda w: (0 if w['label'].startswith('GAIA PLANET') else 1 if w['label'].startswith('KNOWN PLANET HOST') else 2 if w['label'].startswith('GAIA BROWN') else 3, w['mc_mj'])))
    today = time.strftime("%-d %b %Y")
    stats = [(f"{nstars}", "stars scanned"), (f"{len(sig)}", "signals found"), (f"{n_kp}", "known planets recovered"),
             (f"{n_new}", "new candidates"), (f"{w_pl}", "Gaia planet-mass companions"), (f"{nknown:,}", "known worlds on file")]

    html = f"""<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>SKYSWEEP Sky Report</title>
<link rel=preconnect href=https://fonts.googleapis.com><link rel=preconnect href=https://fonts.gstatic.com crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap" rel=stylesheet>
<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/plotly.js/2.35.2/plotly.min.js"></script>
<style>
:root{{--bg:#fafafa;--ink:#171717;--body:#4d4d4d;--muted:#8f8f8f;--line:#ebebeb;--card:#fff;--panel:#000;--new:#e5484d;--warn:#d97706;--known:#2f7d5b;--cand:#4c6fbf;
--sans:"Geist",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;--mono:"Geist Mono",ui-monospace,SFMono-Regular,Menlo,monospace}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0a0a0a;--ink:#ededed;--body:#a1a1a1;--muted:#707070;--line:#242424;--card:#111;color-scheme:dark}}}}
*{{box-sizing:border-box}} html{{-webkit-text-size-adjust:100%}}
body{{margin:0;background:var(--bg);color:var(--body);font:16px/1.75 var(--sans);-webkit-font-smoothing:antialiased}}
a{{color:var(--ink);text-underline-offset:3px}} b{{color:var(--ink);font-weight:600}}
nav{{display:flex;align-items:center;gap:28px;padding:18px max(16px,env(safe-area-inset-left));max-width:1440px;margin:0 auto;font-size:14px}}
nav .mark{{display:flex;align-items:center;gap:10px;color:var(--ink);font-weight:600;letter-spacing:.02em;text-decoration:none}}
nav .mark svg{{width:22px;height:22px}} nav a.l{{color:var(--body);text-decoration:none}} nav a.l:hover{{color:var(--ink)}} nav .sp{{flex:1}}
nav .btn{{background:var(--ink);color:var(--bg);padding:6px 12px;border-radius:6px;text-decoration:none;font-weight:500}}
.wrap{{max-width:1104px;margin:0 auto;padding:0 max(16px,env(safe-area-inset-right)) 0 max(16px,env(safe-area-inset-left));display:grid;grid-template-columns:minmax(0,680px) 1fr;column-gap:96px}}
.wrap>*{{grid-column:1}} .rail{{grid-column:2;grid-row:1 / span 3;align-self:start;position:sticky;top:24px;font-size:14px;color:var(--body);line-height:2;padding-top:4px}}
.eyebrow{{font-size:14px;color:var(--body);margin:80px 0 12px}}
h1{{font-size:clamp(34px,5vw,48px);line-height:1.08;letter-spacing:-.045em;color:var(--ink);font-weight:500;margin:0 0 20px;text-wrap:balance}}
.by{{font-size:14px;color:var(--ink);margin-bottom:56px}} .dek{{font-style:italic;color:var(--ink);margin:0 0 40px}}
h2{{font-size:clamp(24px,3vw,32px);line-height:1.2;letter-spacing:-.03em;color:var(--ink);font-weight:500;margin:72px 0 16px;text-wrap:balance}}
h3{{font-size:20px;letter-spacing:-.02em;color:var(--ink);font-weight:500;margin:40px 0 8px}}
ul.find{{padding-left:22px;margin:24px 0}} ul.find li{{margin:10px 0;padding-left:6px}} ul.find li::marker{{color:#a8a8a8}}
.hero{{background:var(--panel);color:#ededed;margin:72px auto 0;max-width:1440px;padding:56px max(16px,5vw) 40px}}
.hero .top{{display:flex;justify-content:space-between;align-items:flex-start;gap:24px;flex-wrap:wrap}}
.hero .ttl{{font:600 clamp(28px,4vw,56px)/1 var(--sans);letter-spacing:-.05em}} .hero .ttl span{{border:3px solid #fff;border-radius:999px;padding:0 .35em;margin-left:.2em;font-size:.72em;vertical-align:.12em}}
.hero .cap{{max-width:360px;font-size:14px;color:#a1a1a1;line-height:1.6}}
#stream{{width:100%;height:clamp(260px,40vw,520px);margin-top:28px}} .legend{{display:flex;flex-wrap:wrap;gap:8px 22px;font-size:13px;color:#a1a1a1;margin-top:18px}}
.legend i{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:8px;vertical-align:-1px}}
.tip{{position:fixed;pointer-events:none;background:#fff;color:#171717;font:12px/1.5 var(--mono);padding:8px 10px;border-radius:6px;box-shadow:0 4px 16px rgba(0,0,0,.25);opacity:0;transition:opacity .12s}}
.stats{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:8px;overflow:hidden;margin:32px 0}}
.stats div{{background:var(--card);padding:20px 20px 16px}} .stats b{{display:block;font:500 32px/1.1 var(--sans);letter-spacing:-.04em}} .stats span{{font-size:13px}}
.panel{{background:#0b0f17;border-radius:8px;margin:16px 0;padding:12px;overflow:hidden}} .panel img{{display:block;width:100%;height:auto}}
.chart{{background:var(--panel);border-radius:8px;padding:16px;margin:24px 0}} #map{{height:clamp(360px,60vw,620px)}} #wob{{height:420px}}
.row{{border-top:1px solid var(--line)}} .row:last-of-type{{border-bottom:1px solid var(--line)}}
.row summary{{list-style:none;cursor:pointer;display:grid;grid-template-columns:172px 132px 104px 76px 72px minmax(0,1fr);align-items:center;gap:12px;padding:14px 4px;font-size:14px}}
.row summary::-webkit-details-marker{{display:none}} .row summary:hover{{background:var(--card)}} .row[open] summary{{background:var(--card)}}
.tic{{font-family:var(--mono);color:var(--ink)}} .num{{font-family:var(--mono);color:var(--ink);text-align:right}} .num small{{color:var(--muted);font-size:11px}}
.match{{color:var(--body);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.body{{padding:4px 4px 20px}} .body p{{margin:8px 0;font-size:14px}} .mono{{font:13px/1.7 var(--mono);color:var(--body)}} .flag{{color:var(--warn);font-size:14px}}
.sub{{display:flex;align-items:center;gap:12px;flex-wrap:wrap;font-size:14px;margin-top:20px}}
.row summary .pill{{justify-self:start}} .pill{{display:inline-block;font:500 12px/1 var(--sans);padding:6px 9px;border-radius:999px;white-space:nowrap;background:color-mix(in srgb,currentColor 12%,transparent)}}
.pill.new{{color:var(--new)}} .pill.warn{{color:var(--warn)}} .pill.known{{color:var(--known)}} .pill.cand{{color:var(--cand)}} .pill.muted{{color:var(--muted)}}
.tw{{overflow-x:auto;margin:16px 0 0;border:1px solid var(--line);border-radius:8px;background:var(--card)}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th{{text-align:left;font-weight:500;color:var(--muted);padding:10px 12px;border-bottom:1px solid var(--line);white-space:nowrap}}
td{{padding:9px 12px;border-bottom:1px solid var(--line);white-space:nowrap;color:var(--ink)}} td.r,th.r{{text-align:right;font-family:var(--mono)}} td.note{{color:var(--body);white-space:normal;min-width:260px}}
tr:last-child td{{border-bottom:0}} .wide{{grid-column:1 / -1}}
footer{{max-width:1104px;margin:120px auto 0;padding:32px 16px 64px;border-top:1px solid var(--line);font-size:13px;display:flex;justify-content:space-between;gap:24px;flex-wrap:wrap}}
@media (max-width:900px){{.wrap{{grid-template-columns:minmax(0,1fr)}} .rail{{grid-column:1;grid-row:auto;position:static;display:flex;gap:18px;flex-wrap:wrap}}
 .stats{{grid-template-columns:repeat(2,minmax(0,1fr))}} .row summary{{grid-template-columns:minmax(0,1fr) auto auto}} .hide-s,.row summary .tic{{display:none}} nav a.l{{display:none}}}}
</style></head><body>
<nav><a class=mark href="#top"><svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="4.2" fill="currentColor"/><ellipse cx="12" cy="12" rx="10.5" ry="4" stroke="currentColor" stroke-width="1.6" transform="rotate(-24 12 12)"/></svg>SKYSWEEP</a>
<a class=l href="#transits">Transit hunt</a><a class=l href="#wobble">Wobble hunt</a><a class=l href="#map-s">Sky map</a><a class=l href="#method">Method</a><span class=sp></span>
<a class=btn href="https://exofop.ipac.caltech.edu/tess/" target=_blank rel=noopener>ExoFOP</a></nav>
<main id=top>
<div class=wrap>
  <p class=eyebrow>Report</p>
  <h1>The State of the Sky Sweep</h1>
  <p class=by>SKYSWEEP · NASA TESS, ESA Gaia DR3 and the NASA Exoplanet Archive</p>
  <aside class=rail><div>{today}</div><div>{nstars} stars · {len(sig)} signals</div><div>{len(wob)} Gaia orbits kept</div></aside>
</div>
<div class=wrap>
  <p class=dek>Planet hunt — light dips, star wobble and pixel images, checked against everything already known</p>
  <h2 style="margin-top:0">No single method finds every planet,<br>so this sweep runs three</h2>
  <p>SKYSWEEP looks for the dip a planet makes when it crosses its star, for the wobble its pull gives the star, and in the telescope's own pixels to see which star the light actually left. Every signal is compared with the {nknown:,} planets and candidates already on record.</p>
  <ul class=find>{''.join(f'<li><b>{H.escape(t)}</b> {H.escape(d)}</li>' for t, d in bullets)}</ul>
</div>
<section class=hero aria-label="Planets discovered per year">
  <div class=top><div class=ttl>EXOPLANETS<span>BY YEAR</span></div>
  <p class=cap>Every confirmed planet in the NASA Exoplanet Archive, by the year it was found and the method that found it. Transits took over once Kepler's results arrived; TESS has carried them since 2018.</p></div>
  <svg id=stream role=img aria-label="Streamgraph of planet discoveries per year by method"></svg>
  <div class=legend id=legend></div>
</section>
<div class=wrap>
  <div class=stats>{''.join(f'<div><b>{v}</b><span>{k}</span></div>' for v, k in stats)}</div>
  <h2 id=transits>Transit hunt</h2>
  <p>Dips in TESS starlight, found with a Box Least Squares search, then vetted: depth on odd and even orbits, a secondary eclipse, size, shape, Gaia's own orbit and radial-velocity data, and a pixel-level difference image. Click a row for the evidence.</p>
</div>
<div class="wrap"><div class=wide>{''.join(rows) or '<p>No signals yet. Run <code>skysweep.py hunt</code>.</p>'}</div></div>
<div class=wrap>
  <h2 id=wobble>Wobble hunt</h2>
  <p>Gaia measured the orbits of 443,000 stars. A small orbit around a normal star means a small companion. Filled dots are true masses from the sky-plane wobble; open dots are minimum masses from line-of-sight speed. Under 13 Jupiter masses is planet territory.</p>
</div>
<div class=wrap><div class="chart wide"><div id=wob></div></div>
<div class="tw wide"><table><tr><th>status</th><th>star</th><th class=r>MJ</th><th class=r>P (d)</th><th class=r>pc</th><th class=r>M★</th><th>Gaia solution</th><th>known as</th><th>notes</th></tr>{wrows}</table></div></div>
<div class=wrap>
  <h2 id=map-s>Sky map</h2>
  <p>Direction is the real sky position; distance from the centre is log₁₀ of the distance in parsecs, so near and far worlds both fit. Drag to rotate.</p>
</div>
<div class=wrap><div class="chart wide"><div id=map></div></div></div>
<div class=wrap>
  <h2 id=method>Method and limits</h2>
  <p><b>A new candidate is not a discovery.</b> It still needs ground-based photometry and precise radial velocities. Gaia's wobble candidates include binary stars that hide their second star; the notes column marks the suspicious ones.</p>
  <p>Data: NASA Exoplanet Archive (Caltech/IPAC), MAST (STScI) TESS light curves and pixels, ESA Gaia DR3, DSS2 via CDS hips2fits.</p>
</div>
</main>
<footer><span>SKYSWEEP · open-source planet hunting</span><span>Built from public data · {today}</span></footer>
<div class=tip id=tip></div>
<script>
const rows={json.dumps(stream_rows)};
const keys={json.dumps(list(stream))};
const pal={{"Transit · ground surveys":"#f0c7b3","Transit · Kepler":"#e07a4f","Transit · K2":"#c85f33","Transit · TESS":"#e8a283","Transit · other space":"#a84a24",
"Radial velocity · Europe":"#4c6fbf","Radial velocity · US":"#7f9be0","Radial velocity · other":"#2f4f99","Microlensing":"#3e9c7a","Direct imaging":"#b05c8c","Astrometry":"#9a7b2e","Timing & other":"#d6d0c4"}};
function drawStream(){{
  const svg=d3.select('#stream'); svg.selectAll('*').remove();
  const W=svg.node().clientWidth,Hh=svg.node().clientHeight,m={{t:10,b:28}};
  const st=d3.stack().keys(keys).offset(d3.stackOffsetSilhouette).order(d3.stackOrderNone)(rows);
  const x=d3.scaleLinear().domain(d3.extent(rows,d=>d.year)).range([0,W]);
  const y=d3.scaleLinear().domain([d3.min(st,s=>d3.min(s,d=>d[0])),d3.max(st,s=>d3.max(s,d=>d[1]))]).range([Hh-m.b,m.t]);
  const area=d3.area().x(d=>x(d.data.year)).y0(d=>y(d[0])).y1(d=>y(d[1])).curve(d3.curveBasis);
  const tip=document.getElementById('tip');
  svg.append('g').selectAll('path').data(st).join('path').attr('d',area).attr('fill',d=>pal[d.key]).attr('stroke','rgba(255,255,255,.55)').attr('stroke-width',.8)
    .on('mousemove',(e,d)=>{{const yr=Math.round(x.invert(d3.pointer(e)[0]));const r=rows.find(q=>q.year===yr)||rows[0];
      tip.innerHTML=`<b>${{yr}}</b><br>${{d.key}}: ${{r[d.key]}}<br>all methods: ${{keys.reduce((a,k)=>a+r[k],0)}}`;tip.style.opacity=1;tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';}})
    .on('mouseleave',()=>tip.style.opacity=0);
  const ax=svg.append('g').attr('transform',`translate(0,${{Hh-8}})`);
  [1995,2000,2005,2010,2015,2020,2025].forEach(yr=>{{if(yr<=rows[rows.length-1].year)ax.append('text').attr('x',x(yr)).attr('fill','#707070').attr('font-size',12).attr('font-family','Geist Mono, monospace').attr('text-anchor','middle').text(yr)}});
}}
try{{drawStream();addEventListener('resize',drawStream);}}catch(e){{}}
document.getElementById('legend').innerHTML=keys.map(k=>`<span><i style="background:${{pal[k]}}"></i>${{k}}</span>`).join('');
const dark={{paper_bgcolor:'#000',plot_bgcolor:'#000',font:{{color:'#a1a1a1',family:'Geist, sans-serif',size:12}}}};
try{{Plotly.newPlot('map',{json.dumps(map_traces)},Object.assign({{margin:{{l:0,r:0,t:0,b:0}},showlegend:true,legend:{{x:0,y:1,font:{{color:'#ededed'}}}},
  scene:{{xaxis:{{visible:false}},yaxis:{{visible:false}},zaxis:{{visible:false}},bgcolor:'#000'}}}},dark),{{displayModeBar:false,responsive:true}});}}catch(e){{}}
try{{Plotly.newPlot('wob',{json.dumps(wob_traces)},Object.assign({{margin:{{l:56,r:16,t:12,b:48}},legend:{{orientation:'h',y:-0.18,font:{{color:'#ededed'}}}},
  xaxis:{{type:'log',title:'orbital period (days)',gridcolor:'#1f1f1f',zeroline:false,dtick:1}},yaxis:{{type:'log',title:'companion mass (Jupiters)',gridcolor:'#1f1f1f',zeroline:false,tickvals:[1,2,3,5,8,13,20]}},
  shapes:[{{type:'line',xref:'paper',x0:0,x1:1,y0:13,y1:13,line:{{color:'#707070',dash:'dot',width:1}}}}],
  annotations:[{{xref:'paper',x:1,y:Math.log10(13),yref:'y',text:'13 MJ · planet / brown dwarf line',showarrow:false,xanchor:'right',yanchor:'bottom',font:{{color:'#a1a1a1',size:11}}}}]}},dark),{{displayModeBar:false,responsive:true}});}}catch(e){{}}
</script></body></html>"""
    out = a.out or os.path.join(HERE, "report.html")
    open(out, "w").write(html)
    print(f"report -> {out}  ({len(sig)} signals, {nstars} stars, {len(wob)} wobble companions)")


def main():
    ap = argparse.ArgumentParser(description="SKYSWEEP — planet hunting in public TESS data")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync")
    h = sub.add_parser("hunt")
    h.add_argument("--tic", nargs="*"); h.add_argument("--targets"); h.add_argument("--sector", type=int)
    h.add_argument("--limit", type=int, default=25); h.add_argument("--tmag-max", type=float, default=13)
    h.add_argument("--max-sectors", type=int, default=4, help="sectors of data per star (more = longer periods, slower)")
    h.add_argument("--pmin", type=float, default=0.5); h.add_argument("--pmax", type=float, default=30)
    h.add_argument("--nperiods-max", type=int, default=80000); h.add_argument("--window-days", type=float, default=1.0, help="trend-removal window in days (must be > 3x the longest transit)")
    h.add_argument("--min-snr", type=float, default=9.0); h.add_argument("--max-signals", type=int, default=3)
    h.add_argument("--workers", type=int, default=2); h.add_argument("--skip-done", action="store_true"); h.add_argument("--keep-cache", action="store_true")
    h.add_argument("--no-gaia", action="store_true", help="skip the Gaia check (distance, wobble, radial velocity, orbits, neighbours)")
    h.add_argument("--no-pixels", action="store_true", help="skip the pixel-image check")
    h.add_argument("--pixel-max", type=int, default=2, help="pixel checks per star (strongest signals first)")
    w = sub.add_parser("wobble", help="find planets from star wobble (Gaia DR3 astrometric + spectroscopic orbits)")
    w.add_argument("--max-dist", type=float, default=100, help="parsecs (bigger = more stars, slower query)")
    w.add_argument("--max-mj", type=float, default=20, help="keep companions up to this many Jupiter masses")
    r = sub.add_parser("report"); r.add_argument("--out")
    a = ap.parse_args()
    os.makedirs(CACHE, exist_ok=True)
    {"sync": cmd_sync, "hunt": cmd_hunt, "wobble": cmd_wobble, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
