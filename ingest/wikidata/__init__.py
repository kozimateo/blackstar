"""Wikidata positions held (P39) for people in public office in the configured countries (WIKIDATA_COUNTRIES,
default Greece Q41 and Cyprus Q229). CC0. Public role data only: name, office, dates, party, and birth date (used
for matching only, never shown on public pages)."""
import logging
from datetime import date

from core.archive import archive_bytes
from core.models import Position
from core.resolve import upsert_entity
from ingest.http import client, get

log = logging.getLogger("ingest.wikidata")
SPARQL = "https://query.wikidata.org/sparql"
COUNTRIES = {"GR": "Q41", "CY": "Q229"}
QUERY = """
SELECT ?st ?person ?personLabel ?personLabelEn ?dob ?epid ?pos ?posLabel ?start ?end ?body ?bodyLabel ?partyLabel WHERE {
  ?person p:P39 ?st . ?st ps:P39 ?pos .
  ?pos wdt:P1001 ?j . { VALUES ?j { wd:%(c)s } } UNION { ?j wdt:P17 wd:%(c)s . }
  OPTIONAL { ?st pq:P580 ?start . } OPTIONAL { ?st pq:P582 ?end . }
  OPTIONAL { ?st pq:P4100 ?party . }
  OPTIONAL { ?person wdt:P569 ?dob . }
  OPTIONAL { ?person wdt:P1186 ?epid . }
  OPTIONAL { ?pos wdt:P2389 ?org . }
  BIND(COALESCE(?org, ?j) AS ?body)
  FILTER((BOUND(?end) && YEAR(?end) >= %(since)d) || (!BOUND(?end) && BOUND(?start) && YEAR(?start) >= %(since)d - 15))
  ?person wdt:P31 wd:Q5 .
  OPTIONAL { ?person rdfs:label ?personLabelEn . FILTER(LANG(?personLabelEn) = "en") }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%(lang)s,en". }
}"""


def _d(v):
    try:
        return date.fromisoformat(v[:10]) if v and not v.startswith("-") else None
    except ValueError:
        return None


def _q(uri):
    return uri.rsplit("/", 1)[-1] if uri else None


def fetch(country="GR", since=2000, transport=None):
    q = QUERY % {"c": COUNTRIES[country], "since": since, "lang": {"GR": "el", "CY": "el"}.get(country, "en")}
    with client(transport, timeout=120, headers={"Accept": "application/sparql-results+json"}) as c:
        r = get(c, SPARQL, params={"query": q}, max_bytes=200_000_000)
    return r.content, r.json()["results"]["bindings"]


def load(session, country="GR", since=2000, transport=None):
    raw, rows = fetch(country, since, transport)
    doc = archive_bytes(session, raw, url=f"{SPARQL}?positions={country}&since={since}", source="wikidata",
                        content_type="application/sparql-results+json", meta={"country": country, "rows": len(rows)})
    people, bodies, n = {}, {}, 0
    for b in rows:
        v = {k: x.get("value") for k, x in b.items()}
        qid = _q(v.get("person"))
        if not qid:
            continue
        if qid not in people:
            name = v.get("personLabel") or v.get("personLabelEn") or qid
            if name == qid:
                continue  # no label: skip rather than show a bare id
            ids = {"wikidata": qid}
            if v.get("epid"):
                ids["ep_mep"] = v["epid"]
            people[qid] = upsert_entity(session, "person", name, country, ids=ids,
                                        attrs={"dob": (v.get("dob") or "")[:10] or None, "name_en": v.get("personLabelEn"),
                                               "public_figure": True}, source_doc_id=doc.id)
        bq = _q(v.get("body"))
        if bq and bq not in bodies:
            bodies[bq] = upsert_entity(session, "public_body", v.get("bodyLabel") or bq, country, ids={"wikidata": bq},
                                       source_doc_id=doc.id)
        key = f"wikidata:{_q(v.get('st')) or v.get('st')}"
        pos = session.query(Position).filter_by(source_key=key).first() or Position(source_key=key)
        pos.person_id, pos.body_id = people[qid].id, bodies[bq].id if bq else None
        pos.role, pos.start, pos.end = (v.get("posLabel") or "")[:120], _d(v.get("start")), _d(v.get("end"))
        pos.party, pos.source_doc_id = (v.get("partyLabel") or None), doc.id
        session.add(pos)
        n += 1
        if n % 1000 == 0:
            session.flush()
    session.flush()
    return {"people": len(people), "bodies": len(bodies), "positions": n}
