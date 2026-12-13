"""Person-match audit (Phase 4 done-when: no wrong person match in a sample of 200).
A "match" is any time two sources were joined into one person: a merge of two records (MergeLog), or a source that
attached to an existing person through a strong ID (e.g. a HowTheyVote MEP joined to the Wikidata person through the EP
id). Writes a review sheet (CSV + markdown) with the name each source used, the joining ID and the evidence.
Birth dates are shown to reviewers only, never published."""
import csv
import random
from datetime import date
from pathlib import Path

from sqlalchemy import func

from core import config
from core.models import Entity, Identifier, MergeLog, SourceDocument


def _joined(session):
    out = []
    for e in session.query(Entity).filter(Entity.kind == "person"):
        if (e.attrs or {}).get("_seen_names"):
            out.append(e.cluster_id)
    return out


def sample(session, n=200, seed=None):
    multi = [c for (c,) in session.query(Entity.cluster_id).filter(Entity.kind == "person")
             .group_by(Entity.cluster_id).having(func.count(Entity.id) > 1)]
    multi = sorted(set(multi) | set(_joined(session)))
    rnd = random.Random(seed if seed is not None else date.today().toordinal())
    pick = rnd.sample(multi, min(n, len(multi)))
    out = Path(config.get("SUITE_REPO", str(Path(__file__).resolve().parents[2]))) / "docs" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"person-audit-{date.today()}"
    rows = []
    for cid in pick:
        ml = session.query(MergeLog).filter(MergeLog.kept_cluster == cid, MergeLog.undone_at.is_(None)).all()
        ev = "; ".join(sorted({f"{(m.features or {}).get('origin', m.decided_by)} p={m.probability:.2f}" for m in ml}))[:300]
        for e in session.query(Entity).filter_by(cluster_id=cid):
            idv = ", ".join(f"{i.scheme}:{i.value}" for i in session.query(Identifier).filter_by(entity_id=e.id))
            src = session.get(SourceDocument, e.source_doc_id).source if e.source_doc_id else ""
            rows.append({"cluster": cid, "entity": e.id, "name": e.canonical_name, "country": e.country, "source": src,
                         "ids": idv, "dob_reviewer_only": (e.attrs or {}).get("dob") or "", "merge_evidence": ev or "record",
                         "verdict (ok/wrong)": "", "reviewer": ""})
            for x in (e.attrs or {}).get("_seen_names") or []:
                rows.append({"cluster": cid, "entity": e.id, "name": x["name"], "country": e.country, "source": x.get("source") or "",
                             "ids": x.get("via") or "", "dob_reviewer_only": "", "merge_evidence": f"joined on {x.get('via')}",
                             "verdict (ok/wrong)": "", "reviewer": ""})
    with open(f"{stem}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["cluster"])
        w.writeheader()
        w.writerows(rows)
    md = [f"# Person-merge audit {date.today()}", "",
          f"{len(pick)} person matches sampled from {len(multi)} (record merges and strong-ID joins between sources). "
          "Mark each cluster ok or wrong in the CSV; a wrong merge is undone from the review page (MergeLog undo), a wrong "
          "ID join by removing that identifier. Done-when: 0 wrong in 200.", "",
          "| cluster | records | names | sources | strong IDs |", "|---|---|---|---|---|"]
    by = {}
    for r in rows:
        by.setdefault(r["cluster"], []).append(r)
    for cid, rs in by.items():
        md.append(f"| {cid} | {len(rs)} | {' / '.join(sorted({r['name'] for r in rs}))[:80]} | "
                  f"{', '.join(sorted({r['source'] for r in rs if r['source']}))} | {', '.join(sorted({r['ids'] for r in rs if r['ids']}))[:90]} |")
    Path(f"{stem}.md").write_text("\n".join(md) + "\n")
    return f"{stem}.csv"
