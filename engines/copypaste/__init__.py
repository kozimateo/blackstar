"""M2 Copy-Paste Consultants: paid studies and reports checked for copied text.

For each report (consulting / study / research contracts, CPV 79xxxxxx, 73xxxxxx, 71xxxxxx):
1. Text from the PDF/DOCX/HTML; OCR (tesseract) when a PDF has no text layer.
2. Copied text: every 8-word sequence is compared with (a) all other reports we hold (same report sold twice; the
   same ministry's earlier reports), (b) Wikipedia, found by searching distinctive phrases of the report and then
   reading the matching articles, (c) web search snippets when a search key is set (BRAVE_API_KEY, optional).
   A word counts as copied when it sits inside a shared run of 8+ words; the share is copied words / all words.
3. An AI-text likelihood (weak signal, never used alone): uniform sentence lengths + stock LLM phrases.
4. € per original page = contract value / (pages × share of original text).
Only the report text and its matches are stored; nothing about private people."""
import logging
import math
import re
import statistics
import time
from datetime import datetime

from core import config
from engines.lobbyprint import _h, fingerprints, words

log = logging.getLogger("engines.copypaste")
RUN = 8                    # words in a shared run before it counts as copied
WORDS_PER_PAGE = 400
CPV_PREFIXES = ("79", "73", "71")
AI_PHRASES = ["it is important to note", "it is worth noting", "in today's rapidly", "plays a crucial role", "delve into",
              "a testament to", "in the realm of", "navigate the complexities", "furthermore,", "moreover,", "in conclusion,",
              "overall,", "seamless", "leverage", "holistic approach", "robust framework", "fostering", "underscores",
              "είναι σημαντικό να σημειωθεί", "διαδραματίζει καθοριστικό ρόλο", "επιπλέον,", "συμπερασματικά,",
              "ολιστική προσέγγιση", "αξίζει να σημειωθεί"]


def extract(data, ocr=True, max_pages=300):
    """(text, pages). PDF text layer first; OCR with tesseract (eng+ell) when there is almost none."""
    from ingest.textutil import clean, doc_text
    pages = None
    if data[:4] == b"%PDF":
        try:
            from pypdf import PdfReader
            pages = len(PdfReader(__import__("io").BytesIO(data)).pages)
        except Exception:  # noqa: BLE001
            pages = None
    text = doc_text(data, max_chars=2_000_000)
    if data[:4] == b"%PDF" and len(text.strip()) < 200 * max(1, min(pages or 1, 5)) and ocr:
        text = clean(_ocr(data, min(pages or 30, 60))) or text
    if pages is None:
        pages = max(1, round(len(words(text)) / WORDS_PER_PAGE))
    return text, pages


def _ocr(data, n_pages):
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    if not (shutil.which("tesseract") and shutil.which("pdftoppm")):
        log.info("OCR skipped: tesseract/pdftoppm not installed")
        return ""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "in.pdf"
        p.write_bytes(data)
        subprocess.run(["pdftoppm", "-r", "200", "-l", str(n_pages), "-gray", str(p), str(Path(d) / "pg")], check=False, timeout=600)
        out = []
        for img in sorted(Path(d).glob("pg*.pgm")):
            r = subprocess.run(["tesseract", str(img), "-", "-l", "eng+ell"], capture_output=True, text=True, timeout=120)
            out.append(r.stdout)
        return "\n".join(out)


def gram_set(ws, k=RUN):
    return {_h(" ".join(ws[i:i + k])) for i in range(max(0, len(ws) - k + 1))}


def coverage(ws, grams, k=RUN):
    """Boolean mask over ws: True where the word is inside a k-gram that also occurs in the source."""
    m = [False] * len(ws)
    for i in range(max(0, len(ws) - k + 1)):
        if _h(" ".join(ws[i:i + k])) in grams:
            for j in range(i, i + k):
                m[j] = True
    return m


def runs(mask):
    out, start = [], None
    for i, v in enumerate(mask + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i))
            start = None
    return out


def lang_of(text):
    greek = len(re.findall(r"[Ͱ-Ͽ]", text[:20000]))
    latin = len(re.findall(r"[a-zA-Z]", text[:20000]))
    return "el" if greek > latin else "en"


def probes(text, n=16, k=8):
    """Distinctive phrases to search for: k consecutive plain words (no digits or symbols, so the exact-phrase search
    sees the same adjacency) from long sentences spread through the report."""
    sents = [s.strip() for s in re.split(r"(?<=[.!;?])\s+|\n+", text) if len(s.split()) >= 12]
    if not sents:
        return []
    step = max(1, len(sents) // n)
    out = []
    for s in sents[::step]:
        toks = [t.strip("()[]{}\"'“”‘’,;:.!?") for t in s.split()]
        ok = [bool(t) and t.isalpha() for t in toks]
        best = None
        for i in range(0, max(0, len(toks) - k + 1)):
            if all(ok[i:i + k]):
                best = i
                if i >= len(toks) // 3:
                    break
        if best is not None:
            out.append(" ".join(toks[best:best + k]))
        if len(out) >= n:
            break
    return out


def _wget(c, api, params, stats, tries=4):
    """Wikipedia API GET that honours 429/Retry-After and maxlag; counts failures so a blocked check is never
    reported as "0% copied"."""
    for k in range(tries):
        try:
            r = c.get(api, params={**params, "maxlag": 5})
        except Exception as e:  # noqa: BLE001
            log.info("wikipedia request failed: %s", e)
            r = None
        if r is not None and r.status_code == 200 and "error" not in r.json():
            stats["ok"] += 1
            return r.json()
        wait = min(60, float((r.headers.get("retry-after") if r is not None else None) or 5 * (k + 1)))
        time.sleep(wait)
    stats["failed"] += 1
    return {}


def wikipedia_sources(text, lang=None, transport=None, max_articles=6, pause=1.0, stats=None):
    """Find Wikipedia articles that contain phrases of the report (exact-phrase search), then return their text."""
    from ingest.http import client
    lang = lang or lang_of(text)
    api = f"https://{lang}.wikipedia.org/w/api.php"
    titles = []
    stats = stats if stats is not None else {"ok": 0, "failed": 0}
    with client(transport, timeout=30) as c:
        for p in probes(text):
            j = _wget(c, api, {"action": "query", "list": "search", "srsearch": f'"{p}"', "srlimit": 3, "format": "json", "srwhat": "text"}, stats)
            hits = j.get("query", {}).get("search", [])
            for h in hits:
                if h["title"] not in titles:
                    titles.append(h["title"])
            time.sleep(pause)
            if len(titles) >= max_articles:
                break
        out = []
        for t in titles[:max_articles]:
            j = _wget(c, api, {"action": "query", "prop": "extracts", "explaintext": 1, "titles": t, "format": "json", "redirects": 1}, stats)
            body = next(iter(j.get("query", {}).get("pages", {}).values()), {}).get("extract") or ""
            if body:
                out.append({"kind": "wikipedia", "ref": f"{lang}:{t}", "title": t, "url": f"https://{lang}.wikipedia.org/wiki/{t.replace(' ', '_')}", "text": body})
            time.sleep(pause)
    return out


def web_sources(text, transport=None):
    """Brave Search snippets for the probe phrases (optional: BRAVE_API_KEY). Snippets are short, so they only
    confirm that a passage exists elsewhere; the share comes from the runs they cover."""
    key = config.get("BRAVE_API_KEY")
    if not key:
        log.info("web search skipped: BRAVE_API_KEY not set")
        return []
    from ingest.http import client
    out = []
    with client(transport, headers={"X-Subscription-Token": key}, timeout=30) as c:
        for p in probes(text, n=8):
            try:
                r = c.get("https://api.search.brave.com/res/v1/web/search", params={"q": f'"{p}"', "count": 5})
                for res in (r.json().get("web", {}).get("results", []) if r.status_code == 200 else []):
                    out.append({"kind": "web", "ref": res.get("url"), "title": res.get("title"), "url": res.get("url"),
                                "text": re.sub(r"<[^>]+>", "", (res.get("description") or "") + " " + " ".join(res.get("extra_snippets") or []))})
            except Exception as e:  # noqa: BLE001
                log.info("web search failed: %s", e)
            time.sleep(1.1)
    return out


def ai_likelihood(text):
    """0..1, weak. Uniform sentence lengths (low burstiness) and stock phrases of language models. Never used alone."""
    sents = [len(s.split()) for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) >= 3]
    if len(sents) < 30:
        return None
    cv = statistics.pstdev(sents) / max(1e-6, statistics.mean(sents))
    low = text.lower()
    per_k = sum(low.count(p) for p in AI_PHRASES) / max(1, len(low.split()) / 1000)
    s_uniform = max(0.0, min(1.0, (0.65 - cv) / 0.35))       # human prose usually has CV ≥ 0.6
    s_phrases = max(0.0, min(1.0, per_k / 4.0))
    return round(0.5 * s_uniform + 0.5 * s_phrases, 2)


def analyse(session, rep, use_wikipedia=True, use_web=True, transport=None, use_reports=True):
    """Fill copied_share, sources, ai_score and eur_per_original_page for one ConsultReport."""
    from core.models import ConsultReport
    ws = words(rep.text)
    if len(ws) < 200:
        rep.checked_at = datetime.utcnow()
        rep.extra = {**(rep.extra or {}), "note": "too little text"}
        return rep
    total = [False] * len(ws)
    srcs = []
    # (a) other reports we hold: fingerprint candidates first (sampled 8-grams), then full coverage
    mine = set(fingerprints(ws))
    for other in (session.query(ConsultReport).filter(ConsultReport.id != rep.id) if use_reports else ()):
        ows = words(other.text)
        if len(mine & set(fingerprints(ows))) < 3:
            continue
        m = coverage(ws, gram_set(ows))
        share = sum(m) / len(ws)
        if share < 0.02:
            continue
        reverse = sum(coverage(ows, gram_set(ws))) / max(1, len(ows))
        kind = "same_buyer" if other.buyer_name and other.buyer_name == rep.buyer_name else "report"
        srcs.append({"kind": kind, "ref": f"report:{other.id}", "title": other.title, "url": other.url, "share": round(share, 3),
                     "reverse_share": round(reverse, 3), "buyer": other.buyer_name, "year": other.year, "runs": runs(m)[:200]})
        total = [a or b for a, b in zip(total, m)]
    # (b) Wikipedia, (c) web snippets
    wstats = {"ok": 0, "failed": 0}
    ext = (wikipedia_sources(rep.text, transport=transport, stats=wstats) if use_wikipedia else []) + (web_sources(rep.text, transport) if use_web else [])
    rep.extra = {**(rep.extra or {}), "wikipedia_requests": wstats,
                 "wikipedia_complete": not use_wikipedia or wstats["failed"] == 0}
    for s in ext:
        m = coverage(ws, gram_set(words(s["text"])))
        share = sum(m) / len(ws)
        if sum(m) < RUN * 2:
            continue
        srcs.append({k: v for k, v in s.items() if k != "text"} | {"share": round(share, 3), "runs": runs(m)[:200]})
        total = [a or b for a, b in zip(total, m)]
    rep.copied_share = round(sum(total) / len(ws), 3)
    rep.words = len(ws)
    rep.sources = sorted(srcs, key=lambda x: -x["share"])
    rep.ai_score = ai_likelihood(rep.text)
    pages = rep.pages or max(1, round(len(ws) / WORDS_PER_PAGE))
    original_pages = max(0.5, pages * (1 - rep.copied_share))
    rep.eur_per_original_page = round(rep.value_eur / original_pages, 2) if rep.value_eur else None
    rep.checked_at = datetime.utcnow()
    return rep


def highlighted(rep, max_words=6000):
    """Report text as segments [{"t": text, "src": index or None}] for the page view."""
    ws = re.findall(r"\S+", rep.text)
    low = words(rep.text)
    # words() drops punctuation-only tokens; map by recomputing on the display tokens
    disp = [w for w in ws if re.search(r"\w", w)]
    owner = [None] * len(low)
    for si, s in enumerate(rep.sources or []):
        for a, b in s.get("runs", []):
            for j in range(a, min(b, len(owner))):
                if owner[j] is None:
                    owner[j] = si
    segs, cur, buf = [], "x", []
    for w, o in zip(disp[:max_words], owner[:max_words]):
        if o != cur and buf:
            segs.append({"t": " ".join(buf), "src": cur})
            buf = []
        cur = o
        buf.append(w)
    if buf:
        segs.append({"t": " ".join(buf), "src": cur})
    return segs


def add_report(session, data=None, url=None, **meta):
    """Store a report (bytes or a public URL fetched safely) with its contract metadata; returns the ConsultReport."""
    import hashlib
    from core import netsafe
    from core.models import ConsultReport
    if data is None:
        r = netsafe.fetch(url, max_bytes=40_000_000, timeout=60)
        if r.status != 200 or not r.body:
            raise ValueError(f"could not fetch the report ({r.status or r.error})")
        data = r.body
    text, pages = extract(data)
    key = meta.pop("source_key", None) or ("sha256:" + hashlib.sha256(data).hexdigest()[:40])
    rep = session.query(ConsultReport).filter_by(source_key=key).first() or ConsultReport(source_key=key)
    rep.text, rep.pages, rep.url, rep.lang = text, pages, url or rep.url, lang_of(text)
    for k, v in meta.items():
        setattr(rep, k, v)
    session.add(rep)
    session.flush()
    return rep


def sector_norms(session, min_reports=10):
    """Median € per original page by CPV division (first 2 digits) where there are enough reports."""
    from core.models import ConsultReport
    by = {}
    for r in session.query(ConsultReport).filter(ConsultReport.eur_per_original_page.isnot(None)):
        by.setdefault((r.cpv or "")[:2], []).append(r.eur_per_original_page)
    return {k: {"median": statistics.median(v), "n": len(v)} for k, v in by.items() if len(v) >= min_reports}


def backtest(session, base_docs, wiki_texts, shares=(0.0, 0.3, 0.6, 0.9), seed=5):
    """Planted copying: build reports from original texts (base_docs) with a known share of paragraphs replaced by
    Wikipedia text and by another report; measure the estimated vs planted share. Returns rows and the error."""
    import random
    rnd = random.Random(seed)
    rows = []
    for bi, base in enumerate(base_docs):
        bw = words(base)
        for target in shares:
            n_copy = int(len(bw) * target)
            donor = words(wiki_texts[(bi + int(target * 10)) % len(wiki_texts)])
            # replace a contiguous middle block with donor text of the same length (split in 3 pieces)
            pieces, left = [], n_copy
            for _ in range(3):
                take = left // 3 if len(pieces) < 2 else left
                start = rnd.randrange(0, max(1, len(donor) - take)) if take < len(donor) else 0
                pieces.append(donor[start:start + take])
                left -= take
            body = list(bw)
            seg = max(1, len(bw) // 3)
            for k, pc in enumerate(pieces):
                at = k * seg
                body[at:at + len(pc)] = pc
            est = sum(coverage(body, gram_set(donor))) / max(1, len(body))
            planted = min(1.0, sum(len(p) for p in pieces) / max(1, len(body)))
            rows.append({"doc": bi, "planted": round(planted, 3), "estimated": round(est, 3), "k01": est > 0.30, "k01_true": planted > 0.30})
    err = [abs(r["planted"] - r["estimated"]) for r in rows]
    tp = sum(r["k01"] and r["k01_true"] for r in rows)
    fp_ = sum(r["k01"] and not r["k01_true"] for r in rows)
    fn = sum(not r["k01"] and r["k01_true"] for r in rows)
    return {"rows": rows, "mean_abs_error": round(statistics.mean(err), 3) if err else None,
            "k01_precision": round(tp / max(1, tp + fp_), 3), "k01_recall": round(tp / max(1, tp + fn), 3)}


__all__ = ["extract", "analyse", "add_report", "highlighted", "sector_norms", "backtest", "ai_likelihood", "math"]
