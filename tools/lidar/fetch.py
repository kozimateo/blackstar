"""Fetch a small area of USGS 3DEP LiDAR (public domain) from its EPT index on AWS, crop it, and save a compact binary."""
import json, math, sys, io, urllib.request, concurrent.futures as cf
import numpy as np, laspy
BASE = sys.argv[1]; lat, lon, half_m, target, out = float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
def get(u): 
    with urllib.request.urlopen(u, timeout=60) as r: return r.read()
ept = json.loads(get(BASE + "/ept.json")); B = ept["bounds"]
def merc(lat, lon): return lon * 20037508.34 / 180, math.log(math.tan((90 + lat) * math.pi / 360)) / (math.pi / 180) * 20037508.34 / 180
cx, cy = merc(lat, lon); k = 1 / math.cos(math.radians(lat)); h = half_m * k
box = (cx - h, cy - h, cx + h, cy + h)
hier = {}
def load_h(key):
    d = json.loads(get(f"{BASE}/ept-hierarchy/{key}.json")); 
    for kk, v in d.items():
        if v == -1 and kk != key: load_h(kk)
        else: hier[kk] = v
load_h("0-0-0-0")
side = B[3] - B[0]
def nb(key):
    d, x, y, z = map(int, key.split("-")); s = side / 2 ** d
    return B[0] + x * s, B[1] + y * s, B[0] + (x + 1) * s, B[1] + (y + 1) * s
sel = [kk for kk, c in hier.items() if c > 0 and not (nb(kk)[2] < box[0] or nb(kk)[0] > box[2] or nb(kk)[3] < box[1] or nb(kk)[1] > box[3])]
sel.sort(key=lambda s: int(s.split("-")[0]))
print("nodes", len(sel), "max depth", max(int(s.split('-')[0]) for s in sel))
pts = []; total = 0; depth_done = -1
def fetch(kk):
    las = laspy.read(io.BytesIO(get(f"{BASE}/ept-data/{kk}.laz")))
    x, y, z = np.asarray(las.x), np.asarray(las.y), np.asarray(las.z)
    m = (x >= box[0]) & (x <= box[2]) & (y >= box[1]) & (y <= box[3])
    cols = [x[m], y[m], z[m], np.asarray(las.intensity)[m], np.asarray(las.classification)[m]]
    return np.stack(cols, 1)
depths = sorted(set(int(s.split("-")[0]) for s in sel))
with cf.ThreadPoolExecutor(8) as ex:
    for d in depths:
        keys = [s for s in sel if int(s.split("-")[0]) == d]
        for a in ex.map(fetch, keys): pts.append(a); total += len(a)
        print("depth", d, "nodes", len(keys), "points", total, flush=True)
        if total >= target: break
P = np.concatenate(pts)
if len(P) > target: P = P[np.random.default_rng(1).choice(len(P), target, replace=False)]
# local metres: x east, y up, z south (three.js style), centred
X = (P[:, 0] - cx) / k; Y = (P[:, 1] - cy) / k; Z = P[:, 2]
cls = P[:, 4].astype(np.uint8); keep = (cls != 7) & (cls != 18)  # drop noise
X, Y, Z, I, cls = X[keep], Y[keep], Z[keep], P[keep, 3], cls[keep]
ground = np.percentile(Z[cls == 2], 5) if (cls == 2).any() else np.percentile(Z, 2)
Z = Z - ground
I = np.clip(I / np.percentile(I, 99) * 255, 0, 255).astype(np.uint8)
q = np.stack([np.round(X * 20), np.round(Z * 20), np.round(-Y * 20)], 1).astype(np.int16)  # 5 cm steps
buf = np.zeros(len(q), dtype=[("p", "<i2", 3), ("i", "u1"), ("c", "u1")]); buf["p"] = q; buf["i"] = I; buf["c"] = cls
buf.tofile(out); print("saved", len(buf), "points", round(len(buf) * 8 / 1e6, 1), "MB  height max", float(Z.max()))
