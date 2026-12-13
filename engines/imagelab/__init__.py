"""O8 Image & Video Lab: one upload → keyframes, metadata, signs of editing or AI generation, a first-seen search in our
own archive, links to reverse image engines, and Geo-Truth checks of place and time. Nothing is stored.

Signs used (each shown with what it means and how strong it is):
- metadata: camera make/model and capture time present or missing; editing or generator software named in the file
  (Photoshop, GIMP, Firefly, DALL·E, Midjourney, Stable Diffusion…); IPTC "digital source type" marking AI media; a C2PA
  content-credentials manifest (who made it, with which tool); an EXIF thumbnail that no longer matches the picture.
- JPEG: estimated quality and signs of being saved more than once.
- error level analysis (ELA): the image is re-saved at a known quality and the difference amplified; pasted or retouched
  areas often show a different error level from the rest (a heat map to look at, not a verdict).
AI detection by pixels alone is unreliable, so the lab only reports markers that are written in the file."""
import base64
import io
import re

AI_TOOLS = re.compile(rb"(DALL[\xc2\xb7\-\s]?E|Midjourney|Stable Diffusion|StableDiffusion|Adobe Firefly|Firefly|Imagen|Ideogram|"
                      rb"Leonardo\.Ai|NovelAI|ComfyUI|Automatic1111|sd-webui|Flux|GPT-4o|OpenAI)", re.I)
EDITORS = re.compile(rb"(Adobe Photoshop|Photoshop|GIMP|Affinity Photo|Pixelmator|Snapseed|Lightroom|Canva|PicsArt|Facetune|Luminar)", re.I)
AI_SOURCE_TYPE = re.compile(rb"(trainedAlgorithmicMedia|compositeWithTrainedAlgorithmicMedia|algorithmicMedia)", re.I)
C2PA = re.compile(rb"(c2pa|jumb)", re.I)


def _jpeg_quality(im):
    """Estimate JPEG quality from the luminance quantisation table (IJG scaling)."""
    q = getattr(im, "quantization", None)
    if not q:
        return None
    t = q.get(0)
    if not t:
        return None
    std = [16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51, 87, 80, 62,
           18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92, 49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99]
    vals = list(t)[:64]
    scale = sum(v * 100.0 / s for v, s in zip(vals, std)) / 64
    qual = (200 - scale) / 2 if scale <= 100 else 5000 / scale
    return max(1, min(100, round(qual)))


def ela(img_bytes, quality=90, max_side=1200):
    """(heat-map PNG as data URL, score). Score = how uneven the error level is across the picture (0..1)."""
    import numpy as np
    from PIL import Image, ImageChops
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    im.thumbnail((max_side, max_side))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=quality)
    re_im = Image.open(io.BytesIO(b.getvalue()))
    diff = np.asarray(ImageChops.difference(im, re_im), dtype=np.float32).max(axis=2)
    if diff.max() <= 0:
        return None, 0.0
    amp = np.clip(diff * (255.0 / max(1.0, np.percentile(diff, 99.5))), 0, 255).astype("uint8")
    h, w = amp.shape
    g = 8
    blocks = amp[: h // g * g, : w // g * g].reshape(h // g, g, w // g, g).mean(axis=(1, 3))
    score = float(np.clip((np.percentile(blocks, 99) - np.median(blocks)) / 255.0 * 2, 0, 1))
    out = io.BytesIO()
    Image.fromarray(amp, "L").save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode(), round(score, 3)


def thumb_mismatch(img_bytes):
    """True when the EXIF thumbnail looks different from the main picture (edited after capture)."""
    from PIL import Image
    from engines.vision import dhash
    try:
        im = Image.open(io.BytesIO(img_bytes))
        raw = None
        for seg, payload in getattr(im, "applist", None) or []:
            if seg == "APP1" and payload.startswith(b"Exif"):
                i = payload.find(b"\xff\xd8", 10)
                if i > 0:
                    raw = payload[i:]
        if not raw:
            return None
        a, b = int(dhash(raw), 16), int(dhash(img_bytes), 16)
        return bin(a ^ b).count("1") > 12
    except Exception:  # noqa: BLE001
        return None


def first_seen(session, img_bytes):
    """Near-identical pictures already in our own archive (perceptual hash), oldest first."""
    from core.models import CitizenPhoto, PhotoHash
    from engines.vision import dhash
    h = int(dhash(img_bytes), 16)
    hits = []
    for p in session.query(PhotoHash.phash, PhotoHash.seen_at, PhotoHash.site):
        if p.phash and bin(int(p.phash, 16) ^ h).count("1") <= 6:
            hits.append({"where": f"rental listing photo ({p.site})", "seen": p.seen_at.isoformat()})
    for p in session.query(CitizenPhoto.dhash, CitizenPhoto.uploaded_at, CitizenPhoto.task_id):
        if p.dhash and bin(int(p.dhash, 16) ^ h).count("1") <= 6:
            hits.append({"where": f"Citizen Check task {p.task_id}", "seen": p.uploaded_at.isoformat()})
    return sorted(hits, key=lambda x: x["seen"])


REVERSE = [("Google Lens", "https://lens.google.com/upload"), ("Bing Visual Search", "https://www.bing.com/visualsearch"),
           ("Yandex Images", "https://yandex.com/images/"), ("TinEye", "https://tineye.com/")]


def analyse(session, data, filename="", lat=None, lon=None, when=None):
    from engines.geotruth import report
    kind = "video" if re.search(r"\.(mp4|mov|m4v|webm|mkv|avi)$", filename or "", re.I) or data[4:8] in (b"ftyp", b"moov") else "image"
    frames = report.keyframes(data) if kind == "video" else [data]
    if not frames:
        raise ValueError("could not read the file")
    main = frames[0]
    findings = []
    ex = report.exif(data) if kind == "image" else {}
    head = data[:400_000]
    if kind == "image":
        if ex.get("camera"):
            findings.append({"sign": f"Camera recorded: {ex['camera']}", "points": "authentic", "weight": "weak"})
        else:
            findings.append({"sign": "No camera information in the file (often stripped by social media)", "points": "unclear", "weight": "weak"})
        if ex.get("time_local"):
            findings.append({"sign": f"Capture time in the file: {ex['time_local']}", "points": "authentic", "weight": "weak"})
    m = AI_TOOLS.search(head)
    if m:
        findings.append({"sign": f"Generator named in the file: {m.group(1).decode(errors='replace')}", "points": "ai", "weight": "strong"})
    if AI_SOURCE_TYPE.search(head):
        findings.append({"sign": "Marked as AI-generated media (IPTC digital source type)", "points": "ai", "weight": "strong"})
    if C2PA.search(head):
        findings.append({"sign": "Content Credentials (C2PA) present: check them at contentcredentials.org/verify", "points": "unclear", "weight": "info"})
    m = EDITORS.search(head)
    if m:
        findings.append({"sign": f"Editing software named in the file: {m.group(1).decode(errors='replace')}", "points": "edited", "weight": "medium"})
    q = None
    ela_png, ela_score = None, None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(main))
        q = _jpeg_quality(im) if im.format == "JPEG" else None
        if q is not None and q < 80:
            findings.append({"sign": f"JPEG quality about {q}: saved at low quality or re-saved (social media, messaging)", "points": "unclear", "weight": "weak"})
        ela_png, ela_score = ela(main)
        if ela_score and ela_score > 0.6 and im.format == "JPEG":
            # textures alone make error levels uneven, so this never decides the verdict: it points where to look
            findings.append({"sign": "Error levels vary across the picture: normal on fine textures, worth a look on flat areas (sky, walls, skin)",
                             "points": "unclear", "weight": "weak"})
    except Exception as e:  # noqa: BLE001
        findings.append({"sign": f"Could not analyse pixels ({type(e).__name__})", "points": "unclear", "weight": "info"})
    tm = thumb_mismatch(data) if kind == "image" else None
    if tm:
        findings.append({"sign": "The small preview stored in the file doesn't match the picture: changed after it was taken", "points": "edited", "weight": "strong"})
    seen = first_seen(session, main)
    if seen:
        findings.append({"sign": f"Seen before in our archive ({seen[0]['where']}, {seen[0]['seen'][:10]})", "points": "reused", "weight": "medium"})
    geo = None
    if lat is not None and lon is not None and when is not None:
        geo = report.check(main, lat, lon, when, kind="image", use_satellite=False)
        findings.append({"sign": f"Geo-Truth for the claimed place and time: {geo['verdict']}", "points": {"contradicted": "edited", "consistent": "authentic"}.get(geo["verdict"], "unclear"),
                         "weight": "strong" if geo["verdict"] == "contradicted" else "medium"})
    pts = [f["points"] for f in findings if f["weight"] in ("strong", "medium")]
    verdict = ("likely AI-generated" if "ai" in pts else "signs of editing or reuse" if any(p in ("edited", "reused") for p in pts)
               else "no signs of manipulation found" if "authentic" in pts else "unclear")
    return {"kind": kind, "frames": len(frames), "verdict": verdict, "findings": findings, "exif": {k: (str(v) if v is not None else None) for k, v in (ex or {}).items()},
            "jpeg_quality": q, "ela": {"heatmap": ela_png, "score": ela_score}, "first_seen": seen, "reverse_search": REVERSE, "geotruth": geo,
            "note": "Nothing you upload is kept. A clean result doesn't prove a picture is real; a sign is a reason to look closer."}
