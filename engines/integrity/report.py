"""Case reports for reviewers: the top-N review batch (Phase 3 'done when') and one-line case rows."""
import csv
from datetime import date

from core import config
from core.models import Case, Entity, Flag


def _names(s, ids, n=3):
    """Companies/people first, then public bodies."""
    ents = [s.query(Entity).filter_by(cluster_id=cid).first() for cid in (ids or [])]
    ents = sorted([e for e in ents if e], key=lambda e: e.kind == "public_body")
    return [e.canonical_name for e in ents[:n]]


def case_rows(s, entity=None, n=50):
    q = s.query(Case).filter(Case.status.in_(("new", "reviewing", "need_data", "confirmed")))
    rows = []
    for c in q.order_by(Case.priority.desc().nullslast(), Case.score.desc()).limit(2000):
        if entity is not None and entity not in (c.entity_ids or []):
            continue
        rows.append(f"#{c.id} {c.tier} score {c.score:.0f} · {', '.join(_names(s, c.entity_ids))} · {(c.summary or '')[:160]}")
        if len(rows) >= n:
            break
    return rows


def review_batch(s, n=20, base_url=""):
    """Top-N open cases by priority, with flags, value and a link, as Markdown + CSV for reviewers to mark
    confirmed / dismissed (reason). The confirmation rate of this batch is the Phase 3 quality number."""
    from core.scoring import TIER_RANK
    pool = s.query(Case).filter(Case.status.in_(("new", "reviewing"))).order_by(Case.priority.desc().nullslast()).limit(5000).all()
    cases = sorted(pool, key=lambda c: (-TIER_RANK.get(c.tier, 0), -(c.priority or 0)))[:n]
    d = config.DATA_DIR / "reports"
    d.mkdir(parents=True, exist_ok=True)
    md, cs = d / f"review-batch-{date.today()}.md", d / f"review-batch-{date.today()}.csv"
    lines = [f"# Review batch {date.today()}: top {len(cases)} cases", "",
             "Mark each case in the review queue as **confirm** (a real lead worth pursuing) or **dismiss** with a reason.",
             "The share confirmed is reported back as the detector quality number.", ""]
    with cs.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case", "tier", "score", "value_eur", "families", "entities", "flags", "link", "decision", "reason"])
        for c in cases:
            flags = s.query(Flag).filter(Flag.id.in_(c.flag_ids or [])).all()
            fl = "; ".join(f"{x.detector_id} {x.summary}" for x in sorted(flags, key=lambda x: -x.strength)[:4])
            names = ", ".join(_names(s, c.entity_ids, 4))
            link = f"{base_url}/review/case/{c.id}"
            w.writerow([c.id, c.tier, round(c.score), round(c.value_eur or 0), " ".join(c.families or []), names, fl, link, "", ""])
            lines += [f"## Case #{c.id} · {c.tier} · score {c.score:.0f} · €{(c.value_eur or 0):,.0f}", f"{names}", ""]
            lines += [f"- **{x.detector_id}** ({x.strength}) {x.summary}" for x in sorted(flags, key=lambda x: -x.strength)[:6]]
            lines += ["", f"[Open in review queue]({link})", ""]
    md.write_text("\n".join(lines))
    return md, cs
