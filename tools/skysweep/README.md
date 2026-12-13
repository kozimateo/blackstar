# SKYSWEEP

Hunts for planets in public space-telescope data three ways: **dips in starlight** (NASA TESS), **pictures** (TESS pixel images and sky photos) and **star motion** (ESA Gaia's wobble and radial-velocity orbits). It checks every signal against everything already discovered: **24,215 known planets and candidates** (NASA confirmed planets, TESS TOIs, Kepler KOIs). Anything that survives the checks and isn't on any list is flagged as a **NEW CANDIDATE**.

## How it works

1. **sync** downloads the full catalogue from the NASA Exoplanet Archive into a local database (`skysweep.db`).
2. **hunt**, for each star:
   - downloads its TESS light curves from MAST (brightness measured every 2 minutes for weeks);
   - removes slow trends and outliers;
   - runs a **Box Least Squares** search, the method NASA uses for regular dips when a planet crosses its star;
   - masks what it found and searches again (up to 3 planets per star).
3. **Vetting** gives each signal a 0–100 score and flags it:
   - weak signal (SNR), or fewer than 3 dips;
   - odd/even dips of different depth, or a secondary dip: signs of an eclipsing binary star;
   - too big for a planet (over 2× Jupiter);
   - dip too long for this star's density;
   - **shape test:** a planet's dip is box-shaped; a smooth wave means a variable star;
   - several close short periods: a pulsating star.
4. **Cross-match:** same star and same period (or a 2×, ½× or 3× alias) as anything on file gives
   `KNOWN PLANET`, `KNOWN CANDIDATE`, `KNOWN FALSE POSITIVE`; otherwise `NEW CANDIDATE`, `ECLIPSING BINARY?`, `VARIABLE STAR` or `FALSE ALARM`.
5. **Other factors (Gaia DR3, ESA)**, for every star:
   - distance, mass and RUWE (a high value means the star wobbles or is double);
   - radial-velocity swing over ~20–40 Gaia visits: a swing too big for anything up to 13 Jupiter masses means a star companion (`ECLIPSING BINARY?`);
   - **Gaia's own orbit solutions:** if Gaia measured an orbit at the same period as the dip, it computes the companion's **mass** (planet, brown dwarf or star);
   - every neighbouring star within 2 TESS pixels, and whether one is bright enough to fake the dip.
6. **Picture scan (pixels)**, for the strongest signals:
   - downloads the TESS pixel images (2-min target pixels, or a full-frame-image cutout);
   - builds a **difference image**: before/after each dip minus during the dip, which shows exactly where the light disappeared;
   - measures the centre of that spot against the target and every Gaia neighbour: `ON TARGET`, `OFF TARGET` (dip comes from a neighbour, labelled `OFF-TARGET (NEIGHBOUR STAR)`), `UNCLEAR` or `TOO WEAK IN PIXELS`;
   - adds a real sky photo (DSS2) with the neighbours marked.
7. **wobble:** a separate hunt that ignores light dips. It scans every Gaia DR3 orbit (443,000 stars) within a distance you choose, turns orbit size into companion mass, and keeps everything under 20 Jupiter masses:
   - true mass from the sky-plane wobble (astrometry), minimum mass from line-of-sight speed;
   - flags stars that look like two stars (which hides a stellar companion);
   - cross-matches with known planets: `KNOWN PLANET`, `KNOWN PLANET HOST (NEW COMPANION?)`, `GAIA PLANET-MASS CANDIDATE` or `GAIA BROWN-DWARF CANDIDATE`.
8. **report** builds `report.html`:
   - counters;
   - a 3D map of every known planet plus your signals (red = new transit candidates, purple = wobble companions);
   - for each signal: the light curve, period search, folded dip, Gaia facts and the pixel / sky-photo panel, with an ExoFOP link;
   - the wobble table, with SIMBAD links.

## Install

```bash
pip install -r requirements.txt
```

## Use

```bash
python skysweep.py sync                                   # once (and again whenever you want fresh catalogues)
python skysweep.py hunt --tic 307210830 150428135         # specific stars
python skysweep.py hunt --sector 14 --limit 200 --workers 4 --skip-done   # 200 random stars from TESS sector 14
python skysweep.py hunt --targets stars.txt               # your own list (one TIC id per line)
python skysweep.py wobble --max-dist 100                  # Gaia star-wobble hunt within 100 parsecs (~3 min)
python skysweep.py report                                 # -> report.html
```

To leave it running overnight, repeat `hunt --sector N --limit 1000 --skip-done` for sectors 1–100. Each star takes about 20–60 s per CPU core.

| Option | Default | What it does |
|---|---|---|
| `--max-sectors` | 4 | sectors of data per star (more = finds longer periods, slower) |
| `--pmin / --pmax` | 0.5 / 30 d | orbital periods searched |
| `--min-snr` | 9 | signal strength needed |
| `--max-signals` | 3 | planets searched per star |
| `--workers` | 2 | stars processed in parallel |
| `--no-gaia` | off | skip the Gaia check (~25 s per star) |
| `--no-pixels` | off | skip the pixel-image check (~10 s per signal) |
| `--pixel-max` | 2 | pixel checks per star |
| `wobble --max-dist` | 100 pc | how far out to scan Gaia orbits |
| `wobble --max-mj` | 20 | heaviest companion kept (Jupiter masses) |

## Tested

Blind runs recovered known planets with the right periods and sizes:

| Star | Found | Real |
|---|---|---|
| WASP-18 | P = 0.9414 d, 14.8 R⊕ | WASP-18 b: 0.9415 d, ~13–15 R⊕ |
| L 98-59 | P = 3.691 d (1.4 R⊕) and 2.253 d (0.9 R⊕) | planets c and b |
| TOI-700 | P = 16.05 d (2.3 R⊕) and 28.07 d | TOI-700 c and e |

- **Pixels:** every recovered planet came back `ON TARGET` (WASP-18 b: the dip centre sits 6″ from the star, ±2″; one TESS pixel is 21″).
- **Gaia mass:** for WASP-18, Gaia's own radial-velocity orbit (P = 0.9415 d, K = 1.94 km/s) gives **10.5 Jupiter masses**; the published value is about 10.2.
- **Wobble hunt (100 pc):** recovered 9 known planets from Gaia orbits alone (HD 81040 b, HD 132406 b, HR 810 b, HD 142 b, HIP 66074 b, Gaia-4 b, HD 164604 b, BD-17 63 b and others). It listed 61 planet-mass and 77 brown-dwarf-mass companions not in NASA's confirmed list; these are unconfirmed, and many will turn out to be binary stars.

In a random batch from sector 14, the pulsating and variable stars were correctly rejected.

## Important

A `NEW CANDIDATE` is **not** a discovery yet. SKYSWEEP already checks the pixels and Gaia; real candidates still need ground-telescope photometry and precise radial velocities.

Open the ExoFOP link for each one. If it still looks real, Planet Hunters TESS and the TESS Follow-up Program (TFOP) take community reports.

## Roadmap (next modules)

- Kepler and K2 light curves (another 500,000+ stars).
- Full-frame-image hunting (millions of fainter stars) with multi-sector stacking.
- Moving objects: asteroids and comets in survey images (ZTF / NEOWISE), cross-matched with JPL and the Minor Planet Center.

## Data

- NASA Exoplanet Archive (Caltech/IPAC).
- MAST (STScI): TESS SPOC, TESS-SPOC and QLP light curves.
- TESS Input Catalog.
- ESA Gaia DR3 (gaia_source, astrophysical_parameters, nss_two_body_orbit).
- DSS2 sky images via CDS hips2fits.

Uses lightkurve, astropy and astroquery. Licence: MIT.
