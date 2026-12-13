"""Case builder (spec section 7): flags grouped by entity cluster and time window into cases, scored and tiered.
Tier rises produce alert events."""
from collections import defaultdict
from datetime import date

from core import scoring
from core.alerts import dispatch
from core.models import Case, Entity, Flag, now


class _UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def build_cases(session, window_days=730, today=None, channels=None, alert=True):
    today = today or date.today()
    cluster = dict(session.query(Entity.id, Entity.cluster_id).all())
    kinds, sole = {}, set()
    for eid, kind, attrs in session.query(Entity.id, Entity.kind, Entity.attrs):
        kinds[eid] = kind
        if (attrs or {}).get("sole_trader"):
            sole.add(eid)
    ckind = {cluster.get(e, e): k for e, k in kinds.items()}
    flags = session.query(Flag).all()
    fclusters = {f.id: {cluster.get(e, e) for e in (f.entity_ids or []) if e is not None} for f in flags}
    uf = _UF()
    by_cluster = defaultdict(list)
    for f in flags:
        uf.find(f.id)
        # cases centre on companies/people; a buyer joins flags only when the flag names no one else
        # (otherwise one big ministry would glue unrelated suppliers into a single mega-case)
        anchors = {c for c in fclusters[f.id] if ckind.get(c) != "public_body"} or fclusters[f.id]
        for c in anchors:
            by_cluster[c].append(f)
    for c, fl in by_cluster.items():
        fl.sort(key=lambda f: f.event_date or date.min)
        for a, b in zip(fl, fl[1:]):
            if not a.event_date or not b.event_date or (b.event_date - a.event_date).days <= window_days:
                uf.union(a.id, b.id)
    groups = defaultdict(set)
    for f in flags:
        groups[uf.find(f.id)].add(f.id)

    existing = session.query(Case).filter(Case.status != "superseded").all()
    flag_case = {fid: c for c in existing for fid in (c.flag_ids or [])}
    used, changes = set(), []
    fmap = {f.id: f for f in flags}
    for fids in groups.values():
        overlap = defaultdict(int)
        for fid in fids:
            if fid in flag_case:
                overlap[flag_case[fid].id] += 1
        case = None
        if overlap:
            cid = max(overlap, key=lambda k: (overlap[k], -k))
            if cid not in used:
                case = next(c for c in existing if c.id == cid)
        if case is None:
            case = Case(entity_ids=[], flag_ids=[], status="new", first_seen=now())
            session.add(case)
        used.add(case.id) if case.id else None
        fl = [fmap[i] for i in sorted(fids)]
        s, fams = scoring.score([{"detector_id": f.detector_id, "family": f.family, "strength": f.strength} for f in fl])
        old_tier = case.tier if case.id else "low"
        case.flag_ids = sorted(fids)
        case.entity_ids = sorted({c for i in fids for c in fclusters[i]})
        case.score, case.families = s, fams
        case.tier = scoring.tier(s, fams)
        case.value_eur = max([f.value_eur or 0 for f in fl] or [0]) or None
        case.names_person = any(kinds.get(e) == "person" or e in sole for f in fl for e in (f.entity_ids or []))
        latest = max([f.event_date for f in fl if f.event_date] or [today])
        case.priority = scoring.priority(s, case.value_eur, (today - latest).days)
        case.summary = "; ".join(dict.fromkeys(f.summary for f in sorted(fl, key=lambda f: -f.strength) if f.summary))[:2000]
        case.updated_at = now()
        session.flush()
        used.add(case.id)
        if scoring.TIER_RANK[case.tier] > scoring.TIER_RANK.get(old_tier, 0):
            changes.append((case, old_tier, case.tier))
    for c in existing:
        if c.id not in used and c.status in ("new", "reviewing"):
            c.status = "superseded"
    session.flush()
    if alert:
        for case, old, new in changes:
            dispatch(session, {"type": "case_tier", "key": f"case{case.id}:{new}", "tier": new,
                               "entity_ids": case.entity_ids, "subject": f"[{new.upper()}] case {case.id}",
                               "text": f"Case {case.id} is now {new.upper()} (score {case.score:.0f}). {case.summary or ''}"[:3500]},
                     channels)
    return changes
