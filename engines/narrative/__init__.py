"""O7 Narrative Radar: how much a topic is covered in the news (GDELT DOC 2.0, worldwide, open) and in the public
posts we collect (M9: anonymous daily totals only), with spikes marked. Topics from NARRATIVE_TOPICS."""
import statistics
from datetime import date, datetime

from core import config
from core.models import NarrativeTrend
from ingest.http import client, get

GDELT = "https://api.gdeltproject.org/api/v2/doc/doc"
DEFAULT_TOPICS = ["ΟΠΕΚΕΠΕ OR OPEKEPE", "wildfire Greece", "Tempi train", "Greece migration", "Cyprus gas"]


def topics():
    t = config.get("NARRATIVE_TOPICS")
    return [x.strip() for x in t.split(";")] if t else DEFAULT_TOPICS


def _timeline(c, q, mode, span="3months"):
    import time
    for wait in (0, 8, 20):
        time.sleep(wait)
        try:
            j = get(c, GDELT, params={"query": q, "mode": mode, "format": "json", "timespan": span}).json()
            return j.get("timeline") or []
        except Exception:  # noqa: BLE001  (GDELT rate-limits to about one request per 5 s)
            continue
    return []


def gdelt(session, topic, transport=None, span="3months"):
    import time
    with client(transport, timeout=60) as c:
        vol = _timeline(c, topic, "timelinevol", span)
        time.sleep(6)  # GDELT asks for gentle use
        tone = _timeline(c, topic, "timelinetone", span)
        time.sleep(6)
        cty = _timeline(c, topic, "timelinesourcecountry", span)
    tones = {}
    for s in tone:
        for p in s.get("data", []):
            tones[p["date"][:8]] = p["value"]
    top = {}
    for s in cty:
        tot = sum(p["value"] for p in s.get("data", []))
        if tot:
            top[s.get("series")] = tot
    best = dict(sorted(top.items(), key=lambda kv: -kv[1])[:5])
    n = 0
    for s in vol[:1]:
        for p in s.get("data", []):
            d = datetime.strptime(p["date"][:8], "%Y%m%d").date()
            row = session.query(NarrativeTrend).filter_by(topic=topic, day=d, source="gdelt").first() or NarrativeTrend(topic=topic, day=d, source="gdelt")
            row.volume, row.tone, row.top = p["value"], tones.get(p["date"][:8]), best
            session.add(row)
            n += 1
    session.flush()
    return n


def spikes(series, z=4.0, window=28):
    """series: [(day, value)] sorted. Days where value is z robust deviations above the previous `window` days."""
    out = []
    vals = [v or 0 for _, v in series]
    for i in range(window, len(series)):
        base = vals[i - window:i]
        med = statistics.median(base)
        mad = statistics.median([abs(x - med) for x in base]) or (med * 0.1 or 1e-6)
        score = (vals[i] - med) / (1.4826 * mad)
        if score >= z and vals[i] > med * 1.5:
            out.append({"day": str(series[i][0]), "value": vals[i], "usual": round(med, 4), "z": round(score, 1)})
    return out


def social_totals(session, topic):
    """Anonymous daily totals of collected public posts mentioning the topic words (no accounts, no texts kept here)."""
    from sqlalchemy import func
    from core.models import SocialPost
    words = [w for w in topic.replace("OR", " ").split() if len(w) > 3]
    if not words:
        return 0
    q = session.query(func.date(SocialPost.at), func.count()).filter(
        *[SocialPost.text.ilike(f"%{words[0]}%")]).group_by(func.date(SocialPost.at))
    n = 0
    for d, cnt in q:
        d = d if isinstance(d, date) else date.fromisoformat(str(d))
        row = session.query(NarrativeTrend).filter_by(topic=topic, day=d, source="social").first() or NarrativeTrend(topic=topic, day=d, source="social")
        row.volume = cnt
        session.add(row)
        n += 1
    session.flush()
    return n


def radar(session, topic):
    rows = session.query(NarrativeTrend).filter_by(topic=topic, source="gdelt").order_by(NarrativeTrend.day).all()
    series = [(r.day, r.volume) for r in rows]
    return {"topic": topic, "series": [{"day": str(d), "volume": v} for d, v in series],
            "tone": [{"day": str(r.day), "tone": r.tone} for r in rows if r.tone is not None],
            "countries": rows[-1].top if rows else {}, "spikes": spikes(series),
            "social": [{"day": str(r.day), "posts": r.volume} for r in
                       session.query(NarrativeTrend).filter_by(topic=topic, source="social").order_by(NarrativeTrend.day)]}
