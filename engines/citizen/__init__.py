"""M8 Citizen Check: crowd-verified public works sites.

Trigger: a Ghost Project (G) or Promise (R02) flag where the satellite can't decide (indoor works, small sites, cloud).
1. People who opted in and set an area (rounded to ~1 km) get tasks near them: "Photograph site X from the street."
2. They upload photos with what they see: built / partly built / nothing.
3. Each photo is checked: GPS and time from the photo's own data (within 300 m of the site, taken in the last 30 days),
   sun position and daylight vs the photo (Geo-Truth), duplicates (perceptual hash vs every earlier photo).
4. Faces are blurred automatically (YuNet detector, MIT), people's heads and the lower part of every vehicle (number
   plates) too; the photo's metadata is stripped; only the blurred copy is kept.
5. Three or more accepted photos from different people that agree = a verified label on the case.
Rules: public spaces only, never enter private property, no tasks at homes (only public works sites; housing and
individual-beneficiary projects never get tasks). Points and a reputation score per contributor (no real names)."""
import hashlib
import math
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from core import config

LABELS = ("built", "partly_built", "nothing")
MAX_DIST_M = 300
MAX_AGE_DAYS = 30
NEED = 3
HOUSING = ("κατοικ", "housing", "dwelling", "home", "residential", "οικί", "σπίτι")


def _dist(a, b, c, d):
    return math.hypot((a - c) * 111_320, (b - d) * 111_320 * math.cos(math.radians(a)))


def _hash(tok):
    return hashlib.sha256(tok.encode()).hexdigest()


def join(session, handle, lat, lon, radius_km=5):
    """Opt in. The area is stored rounded to 0.01° (~1 km), never an address. Returns (user, token shown once)."""
    from core.models import CitizenUser
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("bad area")
    tok = secrets.token_urlsafe(24)
    u = CitizenUser(handle=(handle or "contributor")[:40], token_hash=_hash(tok), area_lat=round(lat, 2), area_lon=round(lon, 2),
                    radius_km=max(1, min(int(radius_km), 25)), opted_in_at=datetime.utcnow(), points=0, accepted=0, rejected=0, active=True)
    session.add(u)
    session.flush()
    return u, tok


def user_by_token(session, tok):
    from core.models import CitizenUser
    return session.query(CitizenUser).filter_by(token_hash=_hash(tok or ""), active=True).first() if tok else None


def create_tasks(session):
    """Open a task for each G/R flag with a public works site that satellites couldn't settle."""
    from core.models import CitizenTask, Flag, ProjectSite, Promise
    from engines.sat.ghost import is_works
    have = {(t.ref_kind, t.ref_id) for t in session.query(CitizenTask)}
    n = 0
    for f in session.query(Flag).filter(Flag.family.in_(("G", "R"))):
        refs = f.refs or {}
        m = f.metrics or {}
        if m.get("conclusive") is True or m.get("satellite") == "conclusive":
            continue
        site = session.get(ProjectSite, refs["site"]) if isinstance(refs.get("site"), int) else None
        if site and site.lat is not None and is_works(site.name or "") and not any(h in (site.name or "").lower() for h in HOUSING) \
                and (site.shared_point or 1) <= 2 and ("site", site.id) not in have:
            session.add(CitizenTask(ref_kind="site", ref_id=site.id, flag_id=f.id, name=(site.name or "")[:300], lat=site.lat, lon=site.lon,
                                    status="open", created=datetime.utcnow()))
            have.add(("site", site.id))
            n += 1
        pr = session.get(Promise, refs["promise"]) if isinstance(refs.get("promise"), int) else None
        if pr and pr.lat is not None and ("promise", pr.id) not in have and not any(h in (pr.what or "").lower() for h in HOUSING):
            session.add(CitizenTask(ref_kind="promise", ref_id=pr.id, flag_id=f.id, name=pr.what[:300], lat=pr.lat, lon=pr.lon,
                                    status="open", created=datetime.utcnow()))
            have.add(("promise", pr.id))
            n += 1
    session.flush()
    return n


def tasks_near(session, user):
    from core.models import CitizenTask
    out = []
    for t in session.query(CitizenTask).filter(CitizenTask.status == "open"):
        d = _dist(user.area_lat, user.area_lon, t.lat, t.lon)
        if d <= user.radius_km * 1000 + 1500:   # rounding margin of the stored area
            out.append((t, d))
    return [t for t, _ in sorted(out, key=lambda x: x[1])]


# ---------------------------------------------------------------- privacy: blur
_FACE = None


def _faces(img):
    global _FACE
    import cv2
    p = Path(config.DATA_DIR) / "models" / "face_yunet.onnx"
    if not p.exists():
        return []
    h, w = img.shape[:2]
    if _FACE is None:
        _FACE = cv2.FaceDetectorYN.create(str(p), "", (w, h), score_threshold=0.6)
    _FACE.setInputSize((w, h))
    _, faces = _FACE.detect(img)
    return [] if faces is None else [tuple(int(v) for v in f[:4]) for f in faces]


def blur(img_bytes, max_side=1600):
    """Blurred JPEG (no metadata): faces (YuNet), heads of detected people and the lower third of vehicles."""
    import cv2
    import numpy as np
    arr = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        raise ValueError("not an image")
    h, w = arr.shape[:2]
    s = min(1.0, max_side / max(h, w))
    if s < 1:
        arr = cv2.resize(arr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
        h, w = arr.shape[:2]
    boxes = [(x, y, bw, bh) for x, y, bw, bh in _faces(arr)]
    try:
        from engines.vision import COCO_PERSON, detect
        ok, jpg = cv2.imencode(".jpg", arr)
        dets, _ = detect(jpg.tobytes(), conf=0.3)
        for d in dets:
            x1, y1, x2, y2 = d["box"]
            X1, Y1, X2, Y2 = int(x1 * w), int(y1 * h), int(x2 * w), int(y2 * h)
            if d["cls"] == COCO_PERSON:
                boxes.append((X1, Y1, X2 - X1, max(4, int((Y2 - Y1) * 0.3))))
            else:
                boxes.append((X1, Y1 + int((Y2 - Y1) * 0.6), X2 - X1, int((Y2 - Y1) * 0.4)))
    except Exception:  # noqa: BLE001  (detector model missing: faces only)
        pass
    for x, y, bw, bh in boxes:
        x, y = max(0, x - 4), max(0, y - 4)
        bw, bh = min(w - x, bw + 8), min(h - y, bh + 8)
        if bw > 2 and bh > 2:
            roi = arr[y:y + bh, x:x + bw]
            k = max(15, (max(bw, bh) // 3) | 1)
            arr[y:y + bh, x:x + bw] = cv2.GaussianBlur(roi, (k, k), 0)
    ok, out = cv2.imencode(".jpg", arr, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return out.tobytes(), len(boxes)


# ---------------------------------------------------------------- photo checks
def check_photo(session, task, img_bytes, now=None):
    """(accepted, reasons, details). Uses the photo's own GPS and time; Geo-Truth daylight/weather; duplicates."""
    from core.models import CitizenPhoto
    from engines.geotruth import report
    from engines.vision import dhash
    now = now or datetime.utcnow()
    reasons, det = [], {}
    ex = report.exif(img_bytes) or {}
    lat, lon = (ex.get("gps") or (None, None))
    when = ex.get("time_local")
    if when is not None:
        off = ex.get("offset")
        try:
            sign = -1 if str(off).startswith("-") else 1
            hh, mm = str(off).lstrip("+-").split(":")
            delta = timedelta(hours=int(hh), minutes=int(mm)) * sign
        except (ValueError, AttributeError):
            delta = timedelta(hours=round((lon if lon is not None else task.lon) / 15))   # no offset recorded: solar zone
        when = when - delta                                                                # → UTC
    det["exif"] = {"lat": lat, "lon": lon, "time_utc": when.isoformat() if when else None, "camera": ex.get("camera")}
    if lat is None or lon is None:
        reasons.append("no GPS position in the photo (turn on location for the camera)")
    else:
        d = _dist(lat, lon, task.lat, task.lon)
        det["distance_m"] = round(d)
        if d > MAX_DIST_M:
            reasons.append(f"taken {d:.0f} m from the site (must be within {MAX_DIST_M} m)")
    if when is None:
        reasons.append("no time in the photo")
    else:
        when_n = when
        if when_n > now + timedelta(hours=14) or when_n < now - timedelta(days=MAX_AGE_DAYS):
            reasons.append(f"taken {when_n:%Y-%m-%d}: must be from the last {MAX_AGE_DAYS} days")
    hsh = dhash(img_bytes)
    det["dhash"] = hsh
    for p in session.query(CitizenPhoto.dhash, CitizenPhoto.task_id):
        if p.dhash and bin(int(p.dhash, 16) ^ int(hsh, 16)).count("1") <= 6:
            reasons.append("the same picture was already uploaded")
            break
    if lat is not None and when is not None and not reasons:
        try:
            from datetime import timezone
            gt = report.check(img_bytes, lat, lon, when.replace(tzinfo=timezone.utc), use_satellite=False)
            det["geotruth"] = {"verdict": gt["verdict"], "score": gt.get("score")}
            if gt["verdict"] == "contradicted":
                reasons.append("light and weather in the photo don't match the time it says it was taken")
        except Exception as e:  # noqa: BLE001
            det["geotruth"] = {"error": str(e)[:200]}
    return not reasons, reasons, det


def submit(session, user, task, img_bytes, label, now=None):
    """Check, blur and store a photo; update the task's verification and the contributor's points."""
    from core.models import CitizenPhoto
    if label not in LABELS:
        raise ValueError("label must be built, partly_built or nothing")
    ok, reasons, det = check_photo(session, task, img_bytes, now)
    stored = None
    if ok:
        blurred, n_blur = blur(img_bytes)
        d = Path(config.DATA_DIR) / "citizen" / str(task.id)
        d.mkdir(parents=True, exist_ok=True)
        name = hashlib.sha256(blurred).hexdigest()[:24] + ".jpg"
        (d / name).write_bytes(blurred)
        stored, det["blurred_regions"] = f"{task.id}/{name}", n_blur
    ph = CitizenPhoto(task_id=task.id, user_id=user.id, uploaded_at=datetime.utcnow(), label=label, accepted=ok, reasons=reasons,
                      checks=det, dhash=det.get("dhash"), path=stored)
    session.add(ph)
    if ok:
        user.accepted = (user.accepted or 0) + 1
        user.points = (user.points or 0) + 10
    else:
        user.rejected = (user.rejected or 0) + 1
    session.flush()
    verify(session, task)
    return ph


def verify(session, task):
    """Three or more accepted photos from different people (or different days) agreeing = verified label."""
    from collections import Counter
    from core.models import CitizenPhoto, CitizenUser, Flag
    ok = session.query(CitizenPhoto).filter_by(task_id=task.id, accepted=True).all()
    latest = {}
    for p in sorted(ok, key=lambda p: p.uploaded_at):
        latest[p.user_id] = p          # one vote per person
    votes = Counter(p.label for p in latest.values())
    if not votes:
        return None
    label, n = votes.most_common(1)[0]
    if n >= NEED and n / sum(votes.values()) >= 0.75 and task.status != "verified":
        task.status, task.label, task.verified_at = "verified", label, datetime.utcnow()
        for p in latest.values():
            u = session.get(CitizenUser, p.user_id)
            u.points += 5 if p.label == label else 0
        f = session.get(Flag, task.flag_id) if task.flag_id else None
        if f:
            f.metrics = {**(f.metrics or {}), "ground_truth": {"label": label, "photos": n, "verified_at": task.verified_at.isoformat(), "task": task.id}}
    session.flush()
    return task.status


def reputation(u):
    """Smoothed share of accepted photos (Beta(2,2) prior)."""
    return round(((u.accepted or 0) + 2) / ((u.accepted or 0) + (u.rejected or 0) + 4), 3)
