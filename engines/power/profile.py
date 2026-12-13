"""Politician page data. Public role only: offices, declared interests and assets, votes, disclosed trades,
company links from official registers (each with its source document), and flags with innocent explanations.
Never shown: birth date (used for matching only), addresses, private social accounts, undeclared relatives."""
from collections import Counter

from core.models import (Bill, CorrectionRequest, Declaration, Donation, Entity, Flag, Identifier, LobbyMeeting,
                         Position, Relation, SourceDocument, Vote)
from engines.power.circle import circle
from engines.power.money import money_moves

HIDE_ATTRS = {"dob", "address", "postcode", "phone", "email"}
NEUTRAL = ("Flags are patterns worth checking, not findings of wrongdoing. Each one lists innocent explanations. "
           "The person named can send a correction or a reply, which we publish next to the item.")


def _docs(session, ids):
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {d.id: {"id": d.id, "source": d.source, "url": d.url, "fetched": str(d.fetched_at)[:10]}
            for d in session.query(SourceDocument).filter(SourceDocument.id.in_(ids))}


def person_profile(session, cluster_id, reveal_relatives=False):
    members = session.query(Entity).filter_by(cluster_id=cluster_id, kind="person").all()
    if not members:
        return None
    mids = [m.id for m in members]
    main = min(members, key=lambda e: e.id)
    ids = sorted({(i.scheme, i.value) for i in session.query(Identifier).filter(Identifier.entity_id.in_(mids))
                  if i.scheme in ("wikidata", "ep_mep", "uk_mp", "bioguide", "fec_candidate")})
    bodies = {}
    pos = []
    for p in session.query(Position).filter(Position.person_id.in_(mids)).order_by(Position.start.desc().nullslast()):
        b = bodies.get(p.body_id) or session.get(Entity, p.body_id)
        bodies[p.body_id] = b
        pos.append({"role": p.role, "body": b.canonical_name if b else None, "body_id": b.cluster_id if b else None,
                    "party": p.party, "start": str(p.start) if p.start else None, "end": str(p.end) if p.end else None,
                    "source_doc": p.source_doc_id})
    decl = [{"year": d.year, "income": d.income, "assets": d.assets, "filed": str(d.filed_date) if d.filed_date else None,
             "due": str(d.due_date) if d.due_date else None, "sectors": (d.interests or {}).get("sectors") or [],
             "interests": [i for i in ((d.interests or {}).get("items") or [])][:30], "source_doc": d.source_doc_id}
            for d in session.query(Declaration).filter(Declaration.person_id.in_(mids)).order_by(Declaration.year.desc())]
    votes = session.query(Vote, Bill).join(Bill, Bill.id == Vote.bill_id).filter(Vote.person_id.in_(mids))
    vc = Counter()
    recent = []
    for v, b in votes.order_by(Vote.date.desc()).limit(2000):
        vc[(b.sector or "other", v.value)] += 1
        if len(recent) < 15:
            recent.append({"date": str(v.date) if v.date else None, "title": (b.title or "")[:200], "vote": v.value, "url": b.url,
                           "source_doc": b.source_doc_id})
    links = []
    for r, c in session.query(Relation, Entity).join(Entity, Entity.id == Relation.dst_id) \
            .filter(Relation.src_id.in_(mids), Relation.type.in_(("officer_of", "owner_of"))):
        links.append({"company": c.canonical_name, "id": c.cluster_id, "country": c.country,
                      "link": "owner" if r.type == "owner_of" else "officer", "role": (r.attrs or {}).get("role"),
                      "from": str(r.start) if r.start else None, "to": str(r.end) if r.end else None, "source_doc": r.source_doc_id})
    donations = Counter()
    for d in session.query(Donation).filter(Donation.recipient_id.in_(mids)):
        org = session.get(Entity, d.donor_id or d.employer_id) if (d.donor_id or d.employer_id) else None
        if org is not None and org.kind != "person":
            donations[(org.cluster_id, org.canonical_name)] += d.amount or 0
    lobby = [{"date": str(m.date) if m.date else None, "org": session.get(Entity, m.org_id).canonical_name if m.org_id else None,
              "topic": (m.topic or "").split(" | body:")[0][:200], "source_doc": m.source_doc_id}
             for m in session.query(LobbyMeeting).filter(LobbyMeeting.person_id.in_(mids)).order_by(LobbyMeeting.date.desc()).limit(50)]
    flags = [{"detector": f.detector_id, "summary": f.summary, "strength": f.strength, "date": str(f.event_date) if f.event_date else None,
              "innocent": f.innocent_reasons or [], "evidence": f.evidence_doc_ids or []}
             for f in session.query(Flag).filter(Flag.family == "P").order_by(Flag.strength.desc()) if cluster_id in (f.entity_ids or [])]
    replies = [{"section": c.section, "reply": c.public_reply, "date": str(c.handled_at)[:10]}
               for c in session.query(CorrectionRequest).filter_by(subject_cluster=cluster_id, status="published")]
    circ = circle(session, cluster_id, reveal=reveal_relatives)
    money = money_moves(session, mids, cluster_id)
    doc_ids = [m.source_doc_id for m in members] + [p["source_doc"] for p in pos] + [d["source_doc"] for d in decl] + \
              [x["source_doc"] for x in links] + [x["source_doc"] for x in circ["declared_relatives"]] + \
              [v["source_doc"] for v in recent[:5]] + \
              [e for f in flags for e in f["evidence"]]
    sources = _docs(session, doc_ids)
    sections = {"offices": bool(pos), "declarations": bool(decl), "votes": bool(vc), "companies": bool(links),
                "sources": len(sources) >= 2}
    if main.country == "US":  # trade-by-trade disclosure exists only for the US Congress
        sections["money"] = bool(money)
    return {
        "id": cluster_id, "name": main.canonical_name,
        "other_names": sorted({m.canonical_name for m in members} - {main.canonical_name})[:10],
        "country": main.country, "party": next((p["party"] for p in pos if p["party"]), None),
        "ids": [{"scheme": s, "value": v} for s, v in ids],
        "attrs": {k: v for k, v in (main.attrs or {}).items() if k not in HIDE_ATTRS and not k.startswith("_")},
        "positions": pos, "declarations": decl,
        "votes": {"total": sum(vc.values()), "by_sector": [{"sector": s, "vote": v, "n": n} for (s, v), n in vc.most_common(20)],
                  "recent": recent},
        "companies": links, "donations": [{"id": i, "donor": n, "total": round(t, 2)} for (i, n), t in donations.most_common(20)],
        "lobby_meetings": lobby, "money_moves": money, "circle": circ, "flags": flags, "replies": replies,
        "sources": list(sources.values()), "completeness": round(sum(sections.values()) / len(sections), 2),
        "sections": sections, "note": NEUTRAL,
    }


def search(session, q, limit=25):
    from core.normalize import name_latin, name_native
    nn, nl = name_native(q), name_latin(q, kind="person")
    rows = session.query(Entity).filter(Entity.kind == "person", (Entity.name_norm.like(f"%{nn}%")) | (Entity.name_latin.like(f"%{nl}%"))) \
        .limit(400).all()
    holders = {p for (p,) in session.query(Position.person_id).filter(Position.person_id.in_([r.id for r in rows]))} if rows else set()
    out, seen = [], set()
    for r in rows:
        if r.id in holders and r.cluster_id not in seen:
            seen.add(r.cluster_id)
            out.append({"id": r.cluster_id, "name": r.canonical_name, "country": r.country})
        if len(out) >= limit:
            break
    return out


def best_profiles(session, n=10, countries=("GR", "CY")):
    """Officials with the richest public record (for the done-when check: 10 complete pages with sources)."""
    from sqlalchemy import func
    cand = session.query(Position.person_id, func.count(Position.id)).group_by(Position.person_id) \
        .order_by(func.count(Position.id).desc()).limit(3000).all()
    scored = []
    seen = set()
    for pid, _ in cand:
        e = session.get(Entity, pid)
        if not e or e.cluster_id in seen or (countries and e.country not in countries):
            continue
        seen.add(e.cluster_id)
        mids = [m.id for m in session.query(Entity.id).filter_by(cluster_id=e.cluster_id)]
        score = sum([session.query(Declaration).filter(Declaration.person_id.in_(mids)).count() > 0,
                     session.query(Vote).filter(Vote.person_id.in_(mids)).count() > 0,
                     session.query(Relation).filter(Relation.src_id.in_(mids), Relation.type.in_(("officer_of", "owner_of"))).count() > 0])
        scored.append((score, e.cluster_id))
    scored.sort(reverse=True)
    out = []
    for _, cid in scored[: n * 3]:
        p = person_profile(session, cid)
        if p:
            out.append({"id": cid, "name": p["name"], "completeness": p["completeness"], "sources": len(p["sources"]),
                        "sections": p["sections"]})
    out.sort(key=lambda x: (-x["completeness"], -x["sources"]))
    return out[:n]
