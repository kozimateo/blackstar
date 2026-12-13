"""M11 Circle Check: who is around an official, from official sources only.

Two kinds of link, nothing else:
  * declared relatives: named in the official's own asset/interest declaration (Relation declared_relative_of);
  * registry associates: people who sit on the same company board in an official business register.
Relatives' names stay hidden on every page until two different reviewers approve that link (two-person rule).
Never inferred family, never surname matching, never private social accounts or addresses."""
from datetime import datetime, timezone

from core.models import AuditLog, Entity, Relation

REVEAL_APPROVALS = 2


def _approvals(rel):
    return list((rel.attrs or {}).get("approvals") or [])


def is_revealed(rel):
    return len(set(_approvals(rel))) >= REVEAL_APPROVALS


def approve(session, relation_id, reviewer):
    rel = session.get(Relation, relation_id)
    if not rel or rel.type != "declared_relative_of":
        raise ValueError("not a declared-relative link")
    ap = _approvals(rel)
    if reviewer not in ap:
        ap.append(reviewer)
    rel.attrs = {**(rel.attrs or {}), "approvals": ap, "reviewed": len(set(ap)) >= REVEAL_APPROVALS}
    session.add(AuditLog(actor=reviewer, action="m11_approve", object_type="relation", object_id=rel.id,
                         detail={"approvals": len(set(ap)), "at": datetime.now(timezone.utc).isoformat()}))
    session.flush()
    return is_revealed(rel)


def circle(session, cluster_id, reveal=False, max_associates=40):
    ids = [e.id for e in session.query(Entity.id).filter_by(cluster_id=cluster_id)]
    out = {"declared_relatives": [], "registry_associates": []}
    for r, e in session.query(Relation, Entity).join(Entity, Entity.id == Relation.src_id) \
            .filter(Relation.dst_id.in_(ids), Relation.type == "declared_relative_of"):
        shown = reveal or is_revealed(r)
        firms = [{"id": c.cluster_id, "name": c.canonical_name, "link": x.type}
                 for x, c in session.query(Relation, Entity).join(Entity, Entity.id == Relation.dst_id)
                 .filter(Relation.src_id == e.id, Relation.type.in_(("officer_of", "owner_of")))]
        out["declared_relatives"].append({
            "relation_id": r.id, "relation": (r.attrs or {}).get("relation") or "declared relative",
            "name": e.canonical_name if shown else None, "hidden": not shown,
            "approvals": len(set(_approvals(r))), "declared_in": (r.attrs or {}).get("declared_in"),
            "companies": firms if shown else [{"id": f["id"], "name": f["name"], "link": f["link"]} for f in firms],
            "source_doc": r.source_doc_id})
    boards = session.query(Relation).filter(Relation.src_id.in_(ids), Relation.type == "officer_of").all()
    comp_ids = [b.dst_id for b in boards]
    seen = set()
    if comp_ids:
        for r, e in session.query(Relation, Entity).join(Entity, Entity.id == Relation.src_id) \
                .filter(Relation.dst_id.in_(comp_ids), Relation.type == "officer_of", ~Relation.src_id.in_(ids)):
            if e.kind != "person" or e.cluster_id in seen or len(seen) >= max_associates:
                continue
            seen.add(e.cluster_id)
            comp = session.get(Entity, r.dst_id)
            out["registry_associates"].append({"id": e.cluster_id, "name": e.canonical_name, "company": comp.canonical_name,
                                               "company_id": comp.cluster_id, "source_doc": r.source_doc_id})
    return out
