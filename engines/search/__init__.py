"""O10 Unified Search + Graph: one search box for the whole suite.

The query type is recognised (coordinate, domain, ship IMO, wallet, document id, or a name / address / keyword) and
every module is searched; results come grouped by type, each with a link to the page that explains it. The graph view
shows an organisation's or person's links with the type and source of every link ("explain this link" returns the
paths between two nodes with the source document of each step).
Scope rule: no look-ups of private people — no usernames, e-mail addresses or phone numbers. People appear only as
holders of public office (Power Map, public role; shown publicly only once the legal review switches POWER_PUBLIC on),
registered owners/officers of companies, or sanctioned persons."""
import re

from sqlalchemy import or_

from core import config

COORD = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*[, ]\s*(-?\d{1,3}(?:\.\d+)?)\s*$")
DOMAIN = re.compile(r"^(?:https?://)?(?:www\.)?([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9-]{1,63})*\.[a-z]{2,24})(?:/.*)?$", re.I)
IMO = re.compile(r"^(?:IMO\s*)?(\d{7})$", re.I)
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)
PHONE = re.compile(r"^\+?[\d\s().-]{8,}$")
ADA = re.compile(r"^[0-9Α-ΩA-Z]{4,6}[0-9Α-ΩA-Z]{2,}-[0-9Α-ΩA-Z]{3}$")
USERNAME = re.compile(r"^@[\w.]{2,30}$")


def kind_of(q):
    from engines.crypto import chain_of
    q = (q or "").strip()
    if EMAIL.match(q) or USERNAME.match(q) or (PHONE.match(q) and not COORD.match(q) and not IMO.match(q)):
        return "refused"
    if COORD.match(q):
        a, b = (float(x) for x in COORD.match(q).groups())
        if -90 <= a <= 90 and -180 <= b <= 180:
            return "coordinate"
    if chain_of(q):
        return "wallet"
    if IMO.match(q):
        return "imo"
    if ADA.match(q):
        return "document"
    if DOMAIN.match(q) and " " not in q:
        return "domain"
    return "text"


def _people_public():
    return str(config.get("POWER_PUBLIC") or "").lower() in ("1", "true", "yes")


def search(session, q, viewer="public", limit=12):
    """{"kind", "groups": [{"type", "label", "items": [{"title", "subtitle", "url", "flags"}]}], "note"?}."""
    from core.models import (AidProject, AssetSighting, Case, ConsultReport, Contract, CryptoAddress, Entity, GazetteNotice, InfraSnapshot,
                             ProjectSite, Promise, PublicDecision, TextDoc)
    q = (q or "").strip()[:200]
    k = kind_of(q)
    out = {"query": q, "kind": k, "groups": []}
    if not q:
        return out
    if k == "refused":
        out["note"] = ("We don't look up e-mail addresses, phone numbers or usernames: those tools find private people. "
                       "Search for an organisation, a public official, a place, a website, a ship, a wallet or a document.")
        return out

    def group(typ, label, items):
        if items:
            out["groups"].append({"type": typ, "label": label, "items": items[:limit]})

    if k == "coordinate":
        lat, lon = (float(x) for x in COORD.match(q).groups())
        from engines import placetm
        e = placetm.everything(session, lat, lon)
        items = [{"title": f"{len(e[x])} {x.replace('_', ' ')}", "subtitle": "", "url": f"/tools/place?lat={lat}&lon={lon}"} for x in
                 ("projects", "permits", "footprints", "burn_areas", "cameras", "events", "plumes", "promises") if e.get(x)]
        group("place", "This place", [{"title": f"{lat:.5f}, {lon:.5f}", "subtitle": "Everything public about this point",
                                       "url": f"/tools/place?lat={lat}&lon={lon}"}] + items)
        return out
    if k == "wallet":
        from engines.crypto import norm
        a = session.query(CryptoAddress).filter_by(address=norm(q)).first()
        group("wallet", "Wallet", [{"title": q, "subtitle": (f"{a.category}: {a.label}" if a else "not on any public list we hold"),
                                    "url": f"/tools/crypto?address={q}"}])
        return out
    if k == "imo":
        imo = IMO.match(q).group(1)
        rows = session.query(AssetSighting).filter(AssetSighting.imo == imo).order_by(AssetSighting.at.desc()).limit(5).all()
        group("ship", "Ship", [{"title": r.name or f"IMO {imo}", "subtitle": f"{r.category} · last seen {r.at:%Y-%m-%d}", "url": "/tools/watch"} for r in rows] or
              [{"title": f"IMO {imo}", "subtitle": "not seen in our ship feeds", "url": "/tools/watch"}])
        return out
    if k == "domain":
        from engines.infra import norm_domain
        d = norm_domain(q)
        snap = session.query(InfraSnapshot).filter_by(domain=d).order_by(InfraSnapshot.at.desc()).first()
        group("domain", "Website", [{"title": d, "subtitle": "Infra X-ray: who runs it and which sites share its operator", "url": f"/tools/infra?domain={d}"},
                                    {"title": f"Check {d} for scams", "subtitle": "Link Check", "url": f"/tools/link-check?url={d}"}])
        if snap and snap.title:
            out["groups"][-1]["items"][0]["subtitle"] = f"{snap.title} · " + out["groups"][-1]["items"][0]["subtitle"]
    like = f"%{q}%"
    if k == "document":
        r = session.get(PublicDecision, f"diavgeia:{q}")
        group("document", "Public decision", [{"title": (r.subject or q)[:160] if r else q, "subtitle": f"Diavgeia · {r.issue_date}" if r else "Diavgeia",
                                               "url": f"https://diavgeia.gov.gr/decision/view/{q}"}])
    kinds = ["company", "public_body"] + (["person"] if viewer != "public" or _people_public() else [])
    ents = session.query(Entity).filter(Entity.kind.in_(kinds), or_(Entity.canonical_name.ilike(like), Entity.name_latin.ilike(like))).limit(limit * 3).all()
    seen = set()
    items = []
    for e in ents:
        cid = e.cluster_id or e.id
        if cid in seen:
            continue
        seen.add(cid)
        items.append({"title": e.canonical_name, "subtitle": {"company": "Company", "public_body": "Public body", "person": "Public role"}.get(e.kind, e.kind)
                      + (f" · {e.country}" if e.country else "") + (" · media outlet" if (e.attrs or {}).get("media") else ""),
                      "url": f"/tools/company?id={e.id}" if e.kind != "person" else f"/tools/power?id={cid}", "graph": cid})
    group("entity", "Organisations and public officials", items)
    group("contract", "Public contracts", [{"title": (c.title or "")[:160], "subtitle": f"{c.award_date or ''} · €{(c.value_eur or 0):,.0f}", "url": f"/tools/company?id={c.supplier_id or c.buyer_id}"}
                                          for c in session.query(Contract).filter(Contract.title.ilike(like)).order_by(Contract.award_date.desc().nullslast()).limit(limit)])
    group("project", "Public projects", [{"title": (p.name or "")[:160], "subtitle": f"€{(p.funded_amount or 0):,.0f} · {p.fund or ''}", "url": f"/tools/place?lat={p.lat}&lon={p.lon}" if p.lat else "/tools/watchdog"}
                                         for p in session.query(ProjectSite).filter(ProjectSite.name.ilike(like)).limit(limit)])
    group("promise", "Promises", [{"title": p.what[:160], "subtitle": f"{p.said} · {p.status}", "url": "/tools/promises"} for p in session.query(Promise).filter(Promise.what.ilike(like)).limit(limit)])
    group("gazette", "Court and gazette notices", [{"title": g.title, "subtitle": f"{g.kind} · {g.published}", "url": g.url} for g in session.query(GazetteNotice).filter(GazetteNotice.title.ilike(like)).limit(limit)])
    group("report", "Paid studies", [{"title": r.title or "report", "subtitle": f"copied {(r.copied_share or 0):.0%}", "url": "/tools/copy-paste"} for r in session.query(ConsultReport).filter(ConsultReport.title.ilike(like)).limit(limit)])
    group("aid", "Aid projects", [{"title": a.title[:160], "subtitle": a.funder, "url": a.url} for a in session.query(AidProject).filter(AidProject.title.ilike(like)).limit(limit)])
    group("document", "Documents", [{"title": (t.title or t.kind)[:160], "subtitle": f"{t.kind} · {t.date or ''}", "url": t.url} for t in session.query(TextDoc).filter(TextDoc.title.ilike(like), TextDoc.kind.in_(("statement", "position", "amendment"))).limit(limit)])
    cq = session.query(Case).filter(Case.summary.ilike(like))
    cq = cq.filter(Case.status == "published") if viewer == "public" else cq
    group("case", "Cases", [{"title": (c.summary or f"case {c.id}")[:160], "subtitle": f"{c.tier} · {c.status}", "url": f"/cases/{c.id}" if c.status == "published" else f"/review/case/{c.id}"} for c in cq.limit(limit)])
    return out


def graph(session, entity_id, viewer="public", limit=60):
    """Nodes and edges around an entity cluster, each edge with its type and source document."""
    from core.models import Entity, Relation, SourceDocument
    e = session.get(Entity, entity_id)
    if not e:
        return None
    cid = e.cluster_id or e.id
    members = [i for (i,) in session.query(Entity.id).filter(or_(Entity.cluster_id == cid, Entity.id == cid))]
    rels = session.query(Relation).filter(or_(Relation.src_id.in_(members), Relation.dst_id.in_(members))).limit(limit * 3).all()
    ids = {r.src_id for r in rels} | {r.dst_id for r in rels} | set(members)
    ents = {x.id: x for x in session.query(Entity).filter(Entity.id.in_(ids))}
    hide_people = viewer == "public" and not _people_public()
    docs = {d.id: d for d in session.query(SourceDocument).filter(SourceDocument.id.in_({r.source_doc_id for r in rels if r.source_doc_id}))}
    nodes, edges = {}, []
    for r in rels[: limit * 3]:
        a, b = ents.get(r.src_id), ents.get(r.dst_id)
        if not a or not b:
            continue
        if hide_people and (a.kind == "person" or b.kind == "person"):
            continue
        for x in (a, b):
            nodes.setdefault(x.cluster_id or x.id, {"id": x.cluster_id or x.id, "name": x.canonical_name, "kind": x.kind,
                                                   "media": bool((x.attrs or {}).get("media")), "center": (x.cluster_id or x.id) == cid})
        d = docs.get(r.source_doc_id)
        edges.append({"src": a.cluster_id or a.id, "dst": b.cluster_id or b.id, "type": r.type, "start": str(r.start) if r.start else None,
                      "source": {"url": d.url, "source": d.source, "fetched": str(d.fetched_at)[:10] if getattr(d, "fetched_at", None) else None} if d else None})
    nodes.setdefault(cid, {"id": cid, "name": e.canonical_name, "kind": e.kind, "center": True})
    return {"center": cid, "nodes": list(nodes.values())[:limit], "edges": edges[: limit * 2]}


def explain(session, a, b, viewer="public"):
    """Every path of ≤ 3 links between two nodes, each step with the relation type and its source document."""
    from core.graph import Graph
    from core.models import Entity, SourceDocument
    g = Graph(session)
    paths = g.paths(a, b, max_hops=3)[:10]
    names = {}
    out = []
    hide_people = viewer == "public" and not _people_public()
    for p in paths:
        steps = []
        for st in p:
            for c in (st["from"], st["to"]):
                if c not in names:
                    x = session.query(Entity).filter(or_(Entity.cluster_id == c, Entity.id == c)).first()
                    names[c] = (x.canonical_name, x.kind) if x else (str(c), None)
            d = session.get(SourceDocument, st["source_doc_id"]) if st["source_doc_id"] else None
            steps.append({"from": names[st["from"]][0], "to": names[st["to"]][0], "type": st["type"],
                          "source": {"url": d.url, "source": d.source} if d else None})
        if hide_people and any(names[st["from"]][1] == "person" or names[st["to"]][1] == "person" for st in p):
            continue
        out.append(steps)
    return out
