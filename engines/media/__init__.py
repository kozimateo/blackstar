"""O3 Media Ownership Map: who owns each outlet, and what else they own.

Outlets and owners from Wikidata (CC0: newspapers, TV and radio stations, news websites and agencies with their
"owned by" chains), the national media registries where they publish shareholders (loaded from file), and state
advertising money per outlet where published (loaded from file). Owners are joined to the company graph (E2), so the
map shows the owner's other companies, public contracts won by them, and graph links (≤ 2 hops, with sources) to people
in public office (Power Map, public role only). Outlets' websites are added to the Infra X-ray crawl, so news-site
networks run by one operator show up. Coverage tone is not measured yet."""
import logging
from collections import defaultdict

from core.archive import archive_bytes
from core.models import Contract, Entity, Relation
from core.resolve import upsert_entity
from ingest.http import client, get

log = logging.getLogger("engines.media")
SPARQL = "https://query.wikidata.org/sparql"
COUNTRIES = {"GR": "Q41", "CY": "Q229"}
TYPES = {"Q11032": "newspaper", "Q1110794": "daily newspaper", "Q2001305": "TV channel", "Q15265344": "broadcaster",
         "Q14350": "radio station", "Q1153191": "online newspaper", "Q192283": "news agency", "Q41298": "magazine",
         "Q17232649": "news website", "Q1616075": "television station"}
QUERY = """
SELECT ?o ?oLabel ?type ?web ?owner ?ownerLabel ?ownerType ?owner2 ?owner2Label ?owner2Type WHERE {
  VALUES ?type { %(types)s }
  ?o wdt:P31 ?type ; wdt:P17 wd:%(c)s .
  OPTIONAL { ?o wdt:P856 ?web . }
  OPTIONAL { ?o wdt:P127 ?owner . OPTIONAL { ?owner wdt:P31 ?ownerType . }
             OPTIONAL { ?owner wdt:P127 ?owner2 . OPTIONAL { ?owner2 wdt:P31 ?owner2Type . } } }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "el,en". }
}"""


def _q(uri):
    return uri.rsplit("/", 1)[-1] if uri else None


def sync_wikidata(session, country="GR", transport=None):
    q = QUERY % {"c": COUNTRIES[country], "types": " ".join(f"wd:{t}" for t in TYPES)}
    with client(transport, timeout=120, headers={"Accept": "application/sparql-results+json"}) as c:
        r = get(c, SPARQL, params={"query": q}, max_bytes=100_000_000)
    rows = r.json()["results"]["bindings"]
    doc = archive_bytes(session, r.content, url=f"{SPARQL}?media={country}", source="wikidata", content_type="application/sparql-results+json",
                        meta={"country": country, "rows": len(rows)})
    ents, n_out, n_rel = {}, set(), 0

    def ent(qid, label, typ):
        if qid in ents:
            return ents[qid]
        kind = "person" if typ == "Q5" else "company"
        e = upsert_entity(session, kind, label or qid, country=country if kind == "company" else None, ids={"wikidata": qid}, source_doc_id=doc.id)
        ents[qid] = e
        return e
    seen = set()
    for b in rows:
        v = {k: x.get("value") for k, x in b.items()}
        oq = _q(v.get("o"))
        out = ent(oq, v.get("oLabel"), None)
        out.attrs = {**(out.attrs or {}), "media": True, "media_type": TYPES.get(_q(v.get("type")), "outlet"),
                     **({"website": v["web"]} if v.get("web") else {})}
        n_out.add(oq)
        for a, b_, t in (("owner", "ownerLabel", "ownerType"), ("owner2", "owner2Label", "owner2Type")):
            if not v.get(a):
                continue
            own = ent(_q(v[a]), v.get(b_), _q(v.get(t)))
            target = out if a == "owner" else ents[_q(v["owner"])]
            key = (own.id, target.id)
            if key in seen:
                continue
            seen.add(key)
            if not session.query(Relation.id).filter_by(src_id=own.id, dst_id=target.id, type="owner_of").first():
                session.add(Relation(src_id=own.id, dst_id=target.id, type="owner_of", source_doc_id=doc.id, confidence=0.9,
                                     attrs={"source": "wikidata"}))
                n_rel += 1
    session.flush()
    return {"outlets": len(n_out), "ownership_links": n_rel}


def load_registry(session, rows, country, source_url):
    """National media registry rows: outlet, owner, share (optional). Each becomes an owner_of link with its source."""
    raw = "\n".join(f"{r.get('outlet')}\t{r.get('owner')}\t{r.get('share', '')}" for r in rows).encode()
    doc = archive_bytes(session, raw, url=source_url, source="media-registry", content_type="text/tab-separated-values")
    n = 0
    for r in rows:
        if not r.get("outlet") or not r.get("owner"):
            continue
        out = upsert_entity(session, "company", r["outlet"], country=country, source_doc_id=doc.id, reuse_exact_name=True)
        out.attrs = {**(out.attrs or {}), "media": True}
        own = upsert_entity(session, r.get("owner_kind") or "company", r["owner"], country=country, source_doc_id=doc.id, reuse_exact_name=True)
        session.add(Relation(src_id=own.id, dst_id=out.id, type="owner_of", source_doc_id=doc.id, confidence=1.0,
                             attrs={"share": r.get("share"), "source": "registry"}))
        n += 1
    session.flush()
    return n


def load_state_ads(session, rows, source_url):
    """State advertising money per outlet (e.g. published campaign allocation lists): outlet, amount_eur, year, campaign."""
    from core.models import MediaAd
    doc = archive_bytes(session, "\n".join(str(r) for r in rows).encode(), url=source_url, source="state-ads", content_type="text/plain")
    n = 0
    for r in rows:
        out = upsert_entity(session, "company", r["outlet"], country=r.get("country"), source_doc_id=doc.id, reuse_exact_name=True)
        session.add(MediaAd(outlet_id=out.id, amount_eur=float(r["amount_eur"]), year=int(r["year"]), campaign=(r.get("campaign") or "")[:200],
                            payer=(r.get("payer") or "")[:200], source_doc_id=doc.id))
        n += 1
    session.flush()
    return n


def owners_chain(session, outlet_id, depth=3):
    """[[owner, owner's owner, …]] following owner_of links upwards (each step with its source document)."""
    chains, frontier = [], [[outlet_id]]
    for _ in range(depth):
        nxt = []
        for path in frontier:
            ups = session.query(Relation).filter(Relation.dst_id == path[-1], Relation.type == "owner_of").all()
            if not ups:
                if len(path) > 1:
                    chains.append(path)
                continue
            for r in ups:
                if r.src_id not in path:
                    nxt.append(path + [r.src_id])
        frontier = nxt
    chains += [p for p in frontier if len(p) > 1]
    return chains


def outlet_report(session, outlet):
    from core.graph import Graph
    from core.models import MediaAd, Position
    chains = owners_chain(session, outlet.id)
    owners = sorted({i for c in chains for i in c[1:]})
    ent = {e.id: e for e in session.query(Entity).filter(Entity.id.in_(owners + [outlet.id]))}
    clusters = {ent[o].cluster_id or o for o in owners if o in ent}
    # companies the owners own (one level down) and the public contracts those companies won
    owned = {r.dst_id for r in session.query(Relation).filter(Relation.src_id.in_(owners), Relation.type == "owner_of")} - {outlet.id}
    sup = set(owners) | owned
    contracts = session.query(Contract).filter(Contract.supplier_id.in_(sup)).all() if sup else []
    pol = []
    if clusters:
        officials = {p for (p,) in session.query(Position.person_id).distinct()}
        cl = dict(session.query(Entity.id, Entity.cluster_id).filter(Entity.id.in_(officials))) if officials else {}
        off_clusters = {c or i for i, c in cl.items()}
        g = Graph(session)
        for oc in clusters:
            if oc not in g.idx:
                continue
            near = {g.nodes[v] for v in g.g.neighborhood(g.idx[oc], order=2)} & off_clusters
            for pc in sorted(near)[:20]:
                for path in g.paths(oc, pc, max_hops=2)[:1]:
                    pol.append({"official_cluster": pc, "official": names_of(session, pc), "path": path})
    ads = session.query(MediaAd).filter(MediaAd.outlet_id == outlet.id).all()
    return {"outlet": {"id": outlet.id, "name": outlet.canonical_name, **(outlet.attrs or {})},
            "owners": [[{"id": i, "name": ent[i].canonical_name if i in ent else str(i), "kind": ent[i].kind if i in ent else None} for i in c[1:]] for c in chains],
            "owner_companies": len(owned), "contracts": {"count": len(contracts), "value_eur": round(sum(c.value_eur or 0 for c in contracts))},
            "links_to_officials": pol[:20], "state_ads": [{"year": a.year, "amount_eur": a.amount_eur, "campaign": a.campaign, "payer": a.payer} for a in ads]}


def names_of(session, cluster):
    e = session.query(Entity).filter((Entity.cluster_id == cluster) | (Entity.id == cluster)).first()
    return e.canonical_name if e else str(cluster)


def outlets(session, country=None):
    q = session.query(Entity).filter(Entity.attrs.isnot(None))
    out = []
    owned_by = defaultdict(list)
    for r in session.query(Relation).filter(Relation.type == "owner_of"):
        owned_by[r.dst_id].append(r.src_id)
    names = dict(session.query(Entity.id, Entity.canonical_name))
    kinds = dict(session.query(Entity.id, Entity.kind).filter(Entity.id.in_({o for v in owned_by.values() for o in v}))) if owned_by else {}
    for e in q:
        if not (e.attrs or {}).get("media") or (country and e.country != country):
            continue
        out.append({"id": e.id, "name": e.canonical_name, "type": e.attrs.get("media_type"), "website": e.attrs.get("website"),
                    "owners": [names.get(o) for o in owned_by.get(e.id, [])],
                    "owner_kinds": [kinds.get(o) for o in owned_by.get(e.id, [])]})
    return sorted(out, key=lambda r: (not r["owners"], r["name"] or ""))
