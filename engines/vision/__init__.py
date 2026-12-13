"""E5 vision on public cameras, EVENTS-ONLY.

What it does: counts people and vehicles in each snapshot, keeps a coarse 8x8 grid of where vehicles are, and a
fire-colour pixel share. From the history of those numbers it raises camera events (crowding, traffic stopped,
possible fire) into the Disruptions layer.
What it never does: read plates, detect or recognise faces, crop or store images of people or vehicles, or follow
any individual vehicle or person between frames (the grid has no identities). Snapshots are analysed in memory.

Detector: YOLOX-nano (Apache-2.0, ONNX, CPU) by default. LPR-HUD's Ultralytics YOLO11 can be used instead with
E5_BACKEND=ultralytics (AGPL-3.0: only if you accept its licence for a network service)."""
import io
import logging
import statistics
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np

from core import config

log = logging.getLogger("engines.vision")
COCO_PERSON = 0
COCO_VEHICLES = {1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
SIZE = 416
GRID = 8


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort
    p = Path(config.DATA_DIR) / "models" / "yolox_nano.onnx"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing (deploy/install-watch.sh downloads it)")
    return ort.InferenceSession(str(p), providers=["CPUExecutionProvider"])


def _decode(out, size=SIZE):
    grids, strides = [], []
    for s in (8, 16, 32):
        h = w = size // s
        xv, yv = np.meshgrid(np.arange(w), np.arange(h))
        grids.append(np.stack((xv, yv), 2).reshape(1, -1, 2))
        strides.append(np.full((1, h * w, 1), s))
    g, st = np.concatenate(grids, 1), np.concatenate(strides, 1)
    out[..., :2] = (out[..., :2] + g) * st
    out[..., 2:4] = np.exp(out[..., 2:4]) * st
    return out[0]


def _nms(boxes, scores, thr=0.45):
    order = scores.argsort()[::-1]
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        xx1 = np.maximum(boxes[i, 0], boxes[order[1:], 0])
        yy1 = np.maximum(boxes[i, 1], boxes[order[1:], 1])
        xx2 = np.minimum(boxes[i, 2], boxes[order[1:], 2])
        yy2 = np.minimum(boxes[i, 3], boxes[order[1:], 3])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
        iou = inter / (area[i] + area[order[1:]] - inter + 1e-9)
        order = order[1:][iou < thr]
    return keep


@lru_cache(maxsize=1)
def _yolo():
    from ultralytics import YOLO  # AGPL-3.0, opt-in
    return YOLO(str(Path(config.DATA_DIR) / "models" / (config.get("E5_MODEL") or "yolo11n.pt")))


def _detect_ultralytics(im, conf):
    """LPR-HUD's detector, reused in events-only mode: predict (never track), people + vehicle classes only."""
    w, h = im.size
    r = _yolo().predict(np.asarray(im)[..., ::-1], imgsz=640, conf=conf, classes=[COCO_PERSON, *COCO_VEHICLES], verbose=False)[0]
    res = []
    for (x1, y1, x2, y2), k in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist()):
        res.append({"cls": int(k), "box": [max(0, x1 / w), max(0, y1 / h), min(1, x2 / w), min(1, y2 / h)]})
    return res, (w, h)


def detect(img_bytes, conf=0.35):
    """Boxes (x1,y1,x2,y2 in 0..1) and classes of people and vehicles only."""
    from PIL import Image
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    if (config.get("E5_BACKEND") or "yolox").lower() == "ultralytics":
        return _detect_ultralytics(im, conf)
    w, h = im.size
    r = min(SIZE / w, SIZE / h)
    canvas = np.full((SIZE, SIZE, 3), 114, np.uint8)
    rs = im.resize((max(1, int(w * r)), max(1, int(h * r))))
    canvas[: rs.size[1], : rs.size[0]] = np.asarray(rs)[..., ::-1]  # BGR like cv2
    x = canvas.transpose(2, 0, 1)[None].astype(np.float32)
    sess = _session()
    out = _decode(sess.run(None, {sess.get_inputs()[0].name: x})[0].copy())
    cls = out[:, 5:].argmax(1)
    score = out[:, 4] * out[np.arange(len(out)), 5 + cls]
    keep = (score > conf) & np.isin(cls, [COCO_PERSON, *COCO_VEHICLES])
    b, s, c = out[keep, :4], score[keep], cls[keep]
    xyxy = np.stack([b[:, 0] - b[:, 2] / 2, b[:, 1] - b[:, 3] / 2, b[:, 0] + b[:, 2] / 2, b[:, 1] + b[:, 3] / 2], 1) / r
    res = []
    for k in set(c.tolist()):
        m = c == k
        for i in _nms(xyxy[m], s[m]):
            x1, y1, x2, y2 = xyxy[m][i]
            res.append({"cls": int(k), "box": [max(0, x1 / w), max(0, y1 / h), min(1, x2 / w), min(1, y2 / h)]})
    return res, (w, h)


def fire_share(img_bytes):
    from PIL import Image
    a = np.asarray(Image.open(io.BytesIO(img_bytes)).convert("RGB").resize((160, 120)), dtype=np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = (r > 200) & (g > 70) & (g < 200) & (b < 110) & (r - g > 40) & (g > b)
    return round(float(m.mean()), 4)


def dhash(img_bytes):
    from PIL import Image
    a = np.asarray(Image.open(io.BytesIO(img_bytes)).convert("L").resize((9, 8)), dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return f"{int(''.join('1' if x else '0' for x in bits), 2):016x}"


def analyse(img_bytes):
    dets, _ = detect(img_bytes)
    grid = np.zeros((GRID, GRID), np.uint8)
    persons = vehicles = 0
    for d in dets:
        if d["cls"] == COCO_PERSON:
            persons += 1
            continue
        vehicles += 1
        x1, y1, x2, y2 = d["box"]
        grid[int(y1 * GRID): max(int(y1 * GRID) + 1, int(np.ceil(y2 * GRID))), int(x1 * GRID): max(int(x1 * GRID) + 1, int(np.ceil(x2 * GRID)))] = 1
    return {"persons": persons, "vehicles": vehicles, "occupancy": grid.tolist(), "fire_px": fire_share(img_bytes), "img_hash": dhash(img_bytes)}


def events_for(stats, cam):
    """stats: CamStat rows for one camera, oldest first. Returns [(subtype, severity, text)]."""
    out = []
    if len(stats) < 3:
        return out
    last = stats[-1]
    hist = stats[:-1]
    p_med = statistics.median([s.persons or 0 for s in hist]) if hist else 0
    if (last.persons or 0) >= max(15, 3 * p_med + 5):
        out.append(("crowding", "moderate", f"{last.persons} people in view (usual {p_med:.0f})"))
    recent = [s for s in stats if s.at >= last.at - timedelta(minutes=30)]
    if len(recent) >= 4 and recent[-1].at - recent[0].at >= timedelta(minutes=10):
        occ = np.array([s.occupancy for s in recent if s.occupancy], dtype=np.uint8)
        if len(occ) >= 4:
            still = occ.min(axis=0)
            usual = np.array([s.occupancy for s in hist[:-len(recent)] if s.occupancy] or [np.zeros((GRID, GRID))]).mean(axis=0)
            stuck = int(((still == 1) & (usual < 0.5)).sum())
            if stuck >= 3:
                out.append(("traffic stopped", "moderate", f"Vehicles have stayed in the same {stuck} spots for {int((recent[-1].at - recent[0].at).total_seconds() // 60)} min"))
    if (last.fire_px or 0) > 0.01 and len(stats) >= 2 and (stats[-2].fire_px or 0) > 0.01:
        out.append(("possible fire", "severe", "Flame-coloured area in two snapshots in a row (low confidence; check the picture)"))
    return out


def run(session, limit=200, transport=None):
    from core.models import Camera, CamStat
    from engines.cams import snapshot
    from ingest.disruptions import upsert
    cams = session.query(Camera).filter(Camera.vision.is_(True), Camera.status == "live", Camera.kind == "image").limit(limit).all()
    n_ev = 0
    for cam in cams:
        try:
            img, _, age = snapshot(cam, transport)
            a = analyse(img)
        except Exception as e:  # noqa: BLE001
            log.info("vision cam %s: %s", cam.id, e)
            continue
        prev = session.query(CamStat).filter_by(camera_id=cam.id).order_by(CamStat.at.desc()).first()
        if prev and prev.img_hash == a["img_hash"]:
            continue  # picture hasn't changed since last time
        session.add(CamStat(camera_id=cam.id, at=utcnow(), **a))
        session.flush()
        hist = session.query(CamStat).filter(CamStat.camera_id == cam.id, CamStat.at >= utcnow() - timedelta(days=7)).order_by(CamStat.at).all()
        for sub, sev, text in events_for(hist, cam):
            upsert(session, {"source_key": f"cam:{cam.id}:{sub}:{utcnow():%Y%m%d%H}", "type": "camera", "subtype": sub, "severity": sev,
                             "title": f"{sub.capitalize()} at {cam.name}", "description": text, "lat": cam.lat, "lon": cam.lon,
                             "start": utcnow(), "end": utcnow() + timedelta(hours=1), "country": cam.country, "source": "e5",
                             "url": f"/tools/cams#cam={cam.id}"})
            n_ev += 1
    session.query(CamStat).filter(CamStat.at < utcnow() - timedelta(days=8)).delete()
    session.flush()
    return {"cameras": len(cams), "events": n_ev}
