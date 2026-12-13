"""Copernicus DEM GLO-30 (AWS Open Data) heights and the skyline (horizon) seen from a point."""
import math
from functools import lru_cache

import numpy as np

URL = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
       "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif")
DECIM = 3          # read at ~90 m (COG overview), plenty for a horizon
R_EARTH = 6_371_000.0


def tile_url(lat, lon):
    la, lo = math.floor(lat), math.floor(lon)
    return URL.format(ns="N" if la >= 0 else "S", lat=abs(la), ew="E" if lo >= 0 else "W", lon=abs(lo))


@lru_cache(maxsize=8)
def _tile(la, lo):
    import rasterio
    from engines.sat.cog import opener
    try:
        with rasterio.open(tile_url(la + 0.5, lo + 0.5), opener=opener) as ds:
            h, w = ds.height // DECIM, ds.width // DECIM
            a = ds.read(1, out_shape=(h, w)).astype("float32")
            return a, ds.bounds
    except Exception:  # noqa: BLE001  (sea tiles don't exist)
        return None, None


def heights(lats, lons):
    out = np.zeros(len(lats), "float32")
    la_f, lo_f = np.floor(lats).astype(int), np.floor(lons).astype(int)
    for la, lo in set(zip(la_f.tolist(), lo_f.tolist())):
        a, b = _tile(la, lo)
        m = (la_f == la) & (lo_f == lo)
        if a is None:
            continue
        rows = ((b.top - lats[m]) / (b.top - b.bottom) * a.shape[0]).astype(int).clip(0, a.shape[0] - 1)
        cols = ((lons[m] - b.left) / (b.right - b.left) * a.shape[1]).astype(int).clip(0, a.shape[1] - 1)
        out[m] = a[rows, cols]
    return out


def skyline(lat, lon, eye_m=2.0, radius_m=25_000, step_m=90, az_step=1):
    """Horizon elevation angle (degrees) for each azimuth 0..359, from the DEM."""
    az = np.arange(0, 360, az_step, dtype="float64")
    d = np.arange(step_m * 2, radius_m, step_m, dtype="float64")
    A, D = np.meshgrid(np.radians(az), d, indexing="ij")
    dlat = (D * np.cos(A)) / 111_320.0
    dlon = (D * np.sin(A)) / (111_320.0 * math.cos(math.radians(lat)))
    h = heights((lat + dlat).ravel(), (lon + dlon).ravel()).reshape(A.shape)
    h0 = float(heights(np.array([lat]), np.array([lon]))[0]) + eye_m
    ang = np.degrees(np.arctan2(h - h0 - D * D / (2 * R_EARTH) * 0.87, D))  # 0.87: refraction
    return {"azimuth": az.tolist(), "elevation": np.round(ang.max(axis=1), 2).tolist(), "ground_m": round(h0 - eye_m, 1)}


def compare(profile, traced, heading, hfov=60.0, search=25):
    """traced: [(x_frac 0..1 left->right, y_frac 0..1 top->bottom)] of the skyline in the photo. The photo's vertical scale
    is unknown, so shapes are compared after removing mean and scale (Pearson correlation), searching ±search° of heading."""
    if not traced or len(traced) < 5:
        return None
    tx = np.array([p[0] for p in traced])
    ty = -np.array([p[1] for p in traced])
    order = np.argsort(tx)
    tx, ty = tx[order], ty[order]
    az = np.array(profile["azimuth"])
    el = np.array(profile["elevation"])
    best = (-2.0, heading)
    for off in range(-search, search + 1):
        a = (heading + off - hfov / 2 + tx * hfov) % 360
        e = np.interp(a, az, el, period=360)
        if np.std(e) < 0.05 or np.std(ty) < 1e-6:
            continue
        r = float(np.corrcoef(e, ty)[0, 1])
        if r > best[0]:
            best = (r, (heading + off) % 360)
    return {"correlation": round(best[0], 3), "best_heading": best[1], "match": best[0] >= 0.75}
