"""Geo-Truth: does a photo or video match the place and time it is claimed to show?

Checks (each one supports, contradicts or says nothing about the claim, with a plain reason):
  EXIF        camera time and GPS (if still in the file) vs the claim
  daylight    a bright daytime picture claimed at night (or the reverse), from the sun's elevation at the claim
  sun/shadow  the shadow direction and length the user measures vs the computed sun position
  weather     Open-Meteo historical cloud cover, rain and snow for that hour vs what the picture shows
  satellite   nearest Sentinel-2 passes before/after: is the claimed fire/flood/destruction visible there?
  skyline     the horizon traced in the picture vs the horizon computed from the elevation model
  first seen  keyframes + reverse image search links (the user runs them; we upload nothing)
Nothing uploaded is kept: files are processed in memory and dropped."""
import io
import math
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone

import numpy as np

from engines.geotruth.sun import shadow_azimuth, shadow_length_ratio, sun_position

MAX_BYTES = 40_000_000


def _utc(dt):
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def exif(img_bytes):
    from PIL import ExifTags, Image
    try:
        im = Image.open(io.BytesIO(img_bytes))
        ex = im.getexif()
    except Exception:  # noqa: BLE001
        return {}
    tags = {ExifTags.TAGS.get(k, k): v for k, v in ex.items()}
    sub = ex.get_ifd(0x8769) if ex else {}
    tags.update({ExifTags.TAGS.get(k, k): v for k, v in sub.items()})
    gps = ex.get_ifd(0x8825) if ex else {}
    out = {"camera": " ".join(str(tags.get(k, "")) for k in ("Make", "Model")).strip() or None, "software": tags.get("Software")}
    dto = tags.get("DateTimeOriginal") or tags.get("DateTime")
    if dto:
        try:
            out["time_local"] = datetime.strptime(str(dto), "%Y:%m:%d %H:%M:%S")
            out["offset"] = tags.get("OffsetTimeOriginal") or tags.get("OffsetTime")
        except ValueError:
            pass
    if gps and 2 in gps and 4 in gps:
        def deg(v):
            return float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
        lat, lon = deg(gps[2]), deg(gps[4])
        out["gps"] = (-lat if gps.get(1) == "S" else lat, -lon if gps.get(3) == "W" else lon)
    return out


def image_stats(img_bytes):
    from PIL import Image
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    im.thumbnail((320, 320))
    a = np.asarray(im, dtype="float32") / 255
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])
    top = a[: a.shape[0] // 3]
    r, g, b = top[..., 0], top[..., 1], top[..., 2]
    blue_sky = float(((b > r + 0.06) & (b > g) & (b > 0.35)).mean())
    grey_sky = float(((np.abs(r - b) < 0.06) & (np.abs(g - b) < 0.06) & (lum[: a.shape[0] // 3] > 0.45)).mean())
    return {"brightness": round(float(lum.mean()), 3), "blue_sky": round(blue_sky, 3), "grey_sky": round(grey_sky, 3)}


def keyframes(video_bytes, n=4):
    with tempfile.TemporaryDirectory() as d:
        src = f"{d}/in"
        with open(src, "wb") as f:
            f.write(video_bytes)
        subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vf", "select='eq(pict_type\\,I)',scale=640:-2", "-vsync", "vfr",
                        "-frames:v", str(n), f"{d}/k%02d.jpg"], timeout=60, check=False)
        import glob
        return [open(p, "rb").read() for p in sorted(glob.glob(f"{d}/k*.jpg"))]


def weather(lat, lon, when, transport=None):
    from ingest.http import client, get
    day = when.date()
    with client(transport, timeout=30) as c:
        j = get(c, "https://archive-api.open-meteo.com/v1/archive",
                params={"latitude": lat, "longitude": lon, "start_date": str(day), "end_date": str(day), "timezone": "UTC",
                        "hourly": "cloud_cover,precipitation,snowfall,weather_code,is_day"}).json()
    h = j.get("hourly") or {}
    i = min(range(len(h.get("time", []))), key=lambda k: abs(datetime.fromisoformat(h["time"][k]) - when), default=None)
    if i is None:
        return None
    return {k: h[k][i] for k in ("cloud_cover", "precipitation", "snowfall", "weather_code", "is_day")}


def check(img_bytes, lat, lon, when, *, kind="image", event=None, shadow_az=None, shadow_ratio=None, heading=None, hfov=60.0,
          skyline_trace=None, use_satellite=True, transport=None):
    """when: claimed time (aware or UTC). event: None | fire | flood | snow | destruction."""
    if len(img_bytes) > MAX_BYTES:
        raise ValueError("file too large (max 40 MB)")
    when = _utc(when)
    frames = [img_bytes]
    if kind == "video":
        frames = keyframes(img_bytes) or []
        if not frames:
            raise ValueError("couldn't read the video")
    pic = frames[0]
    checks = []

    def add(name, verdict, weight, text, **extra):
        checks.append({"check": name, "verdict": verdict, "weight": weight, "text": text, **extra})

    ex = exif(pic) if kind == "image" else {}
    if ex.get("gps"):
        from engines.space import _km
        km = _km(lat, lon, *ex["gps"])
        if km > 25:
            add("exif_gps", "contradicts", -30, f"The photo's own GPS tag is {km:.0f} km from the claimed place.")
        else:
            add("exif_gps", "supports", 15, f"The photo's GPS tag is {km:.1f} km from the claimed place.")
    if ex.get("time_local"):
        lt = ex["time_local"]
        diffs = [abs((lt - timedelta(hours=o)) - when).total_seconds() / 3600 for o in range(-12, 15)]
        best = min(diffs)
        if best > 48:
            add("exif_time", "contradicts", -30, f"The camera recorded {lt:%Y-%m-%d %H:%M}, more than 2 days from the claim.")
        elif best <= 3:
            add("exif_time", "supports", 10, "The camera's clock matches the claimed time (within a few hours, any time zone).")
    if not ex.get("gps") and not ex.get("time_local") and kind == "image":
        add("exif", "neutral", 0, "No camera metadata (normal for pictures shared on social media).")

    sun = sun_position(lat, lon, when)
    st = image_stats(pic)
    if sun["elevation"] < -8 and st["brightness"] > 0.38 and st["blue_sky"] > 0.05:
        add("daylight", "contradicts", -35, f"The picture shows daylight and blue sky, but the sun was {abs(sun['elevation']):.0f}° below the horizon at the claimed time.")
    elif sun["elevation"] < -12 and st["brightness"] > 0.5:
        add("daylight", "contradicts", -25, f"The picture is evenly bright like daytime, but it was full night (sun {abs(sun['elevation']):.0f}° below the horizon).")
    elif sun["elevation"] > 10 and (st["brightness"] < 0.12 or (st["brightness"] < 0.25 and st["blue_sky"] < 0.01 and st["grey_sky"] < 0.05)):
        add("daylight", "contradicts", -15, "The picture is dark like a night shot, but it was broad daylight at the claimed time.")
    elif sun["elevation"] > 5 and st["brightness"] > 0.3 or sun["elevation"] < -6 and st["brightness"] < 0.2:
        add("daylight", "supports", 5, "Light level fits the time of day.")

    if shadow_az is not None:
        exp = shadow_azimuth(sun["azimuth"])
        diff = abs((shadow_az - exp + 180) % 360 - 180)
        if sun["elevation"] <= 0:
            add("shadow", "contradicts", -25, "Shadows from sunlight, but the sun was down at the claimed time.")
        elif diff <= 15:
            add("shadow", "supports", 20, f"Shadows point {shadow_az:.0f}°; the sun puts them at {exp:.0f}° (difference {diff:.0f}°).")
        elif diff >= 35:
            add("shadow", "contradicts", -30, f"Shadows point {shadow_az:.0f}°, but at the claimed place and time they would point {exp:.0f}°.")
    if shadow_ratio is not None and sun["elevation"] > 0:
        exp_r = shadow_length_ratio(sun["elevation"])
        rel = abs(shadow_ratio - exp_r) / exp_r
        if rel <= 0.3:
            add("shadow_length", "supports", 10, f"Shadow length fits a sun {sun['elevation']:.0f}° high.")
        elif rel >= 0.6:
            add("shadow_length", "contradicts", -20, f"Shadow length ({shadow_ratio:.1f}× height) doesn't fit a sun {sun['elevation']:.0f}° high (expected {exp_r:.1f}×).")

    try:
        w = weather(lat, lon, when, transport)
    except Exception:  # noqa: BLE001
        w = None
    if w:
        if st["blue_sky"] > 0.2 and (w["cloud_cover"] or 0) >= 90 and sun["elevation"] > 0:
            add("weather", "contradicts", -25 if (w["cloud_cover"] or 0) >= 97 else -20,
                f"Clear blue sky in the picture; records show {w['cloud_cover']}% cloud cover that hour"
                f"{' and rain' if (w['precipitation'] or 0) > 0 else ''}.")
        elif st["blue_sky"] > 0.2 and (w["cloud_cover"] or 0) <= 40 and sun["elevation"] > 0:
            add("weather", "supports", 10, f"Clear sky fits the records ({w['cloud_cover']}% cloud cover).")
        if event == "snow" and not (w["snowfall"] or 0) and (w["weather_code"] or 0) not in (71, 73, 75, 77, 85, 86):
            add("weather_snow", "contradicts", -15, "Snow is claimed, but no snowfall was recorded there that hour.")
        if event == "flood" and (w["precipitation"] or 0) == 0:
            add("weather_rain", "neutral", 0, "No rain recorded that hour (floods can follow earlier rain).")
    if use_satellite and event in ("fire", "flood", "destruction"):
        add(*_satellite(lat, lon, when, event))
    if skyline_trace and heading is not None:
        try:
            from engines.geotruth.dem import compare, skyline
            prof = skyline(lat, lon)
            cmp = compare(prof, skyline_trace, heading, hfov)
            if cmp and cmp["match"]:
                add("skyline", "supports", 20, f"The traced horizon matches the terrain seen from the claimed spot (r={cmp['correlation']}).")
            elif cmp:
                add("skyline", "contradicts", -20, f"The traced horizon doesn't match the terrain around the claimed spot (r={cmp['correlation']}).")
        except Exception as e:  # noqa: BLE001
            add("skyline", "neutral", 0, f"Skyline not checked ({type(e).__name__}).")
    score = max(0, min(100, 50 + sum(c["weight"] for c in checks)))
    verdict = "contradicted" if any(c["verdict"] == "contradicts" and c["weight"] <= -25 for c in checks) or score < 35 else \
        "consistent" if score >= 60 else "unclear"
    return {"verdict": verdict, "score": score, "checks": checks, "sun": sun, "image": st, "exif": {k: (str(v) if k == "time_local" else v) for k, v in ex.items()},
            "frames": len(frames), "note": "Each check is evidence, not proof. Nothing you upload is stored."}


def _satellite(lat, lon, when, event):
    from engines import sat
    d = when.date()
    try:
        items = sat.scenes(lon, lat, d - timedelta(days=60), d + timedelta(days=25), max_cloud=50)
        before = [i for i in items if i["date"] < d][::-1]
        after = [i for i in items if i["date"] >= d]
        b = sat.clear_scenes(None, None, before, 2, min_clear=0.7, lon=lon, lat=lat, half_m=400)
        a = sat.clear_scenes(None, None, after, 1, min_clear=0.6, lon=lon, lat=lat, half_m=400)
    except Exception as e:  # noqa: BLE001
        return ("satellite", "neutral", 0, f"Satellite not checked ({type(e).__name__}).")
    if not b or not a:
        return ("satellite", "neutral", 0, "No clear Sentinel-2 images just before and after the claimed date.")
    ch = sat.change(sat.composite([x[2] for x in b]), a[0][2])
    when_a = a[0][0]["date"]
    if event == "fire":
        px = ch["burn"]["pixels"]
        if px >= 25:  # at least 1 ha: smaller changes in a town are not a wildfire
            return ("satellite", "supports", 25, f"Sentinel-2 on {when_a} shows a new burn scar there ({px * 400 / 10000:.1f} ha).")
        if (when_a - d).days <= 20:
            return ("satellite", "contradicts", -25, f"Sentinel-2 on {when_a} shows no burn within 400 m of the claimed spot.")
    if event == "flood":
        wb = float(np.mean([x[1]["_water"].mean() for x in b]))
        wa = float(a[0][1]["_water"].mean())
        if wa - wb > 0.05:
            return ("satellite", "supports", 20, f"Sentinel-2 on {when_a} shows {int((wa - wb) * 100)}% more water than before.")
        if (when_a - d).days <= 5:
            return ("satellite", "contradicts", -15, f"Sentinel-2 on {when_a} shows no extra water at the spot.")
    if event == "destruction":
        px = ch["built_up"]["pixels"] + ch["vegetation_loss"]["pixels"]
        if px >= 10:
            return ("satellite", "supports", 15, f"Sentinel-2 on {when_a} shows visible change at the spot.")
    return ("satellite", "neutral", 0, f"Nearest clear image {when_a}: nothing decisive.")


__all__ = ["math"]
