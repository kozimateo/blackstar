"""O4 Court & Gazette Watch: public court decisions, insolvencies and gazette notices attached to companies and public
bodies (and to officials only through their public role), with alerts.

Sources: The Gazette (UK official public record; Open Government Licence) — corporate insolvency notices only (personal
insolvency and deceased estates are never read); Diavgeia decisions already in the suite; CourtListener opinions (US
courts, free token COURTLISTENER_TOKEN) searched by the names of companies and bodies on watchlists; other national
gazettes and court databases load through the same notice model. Matching is by exact normalised organisation name and
country, or a registry number when the notice carries one; a match is a lead and shows the notice text."""
import logging
import re
from datetime import date, datetime

from core import config

log = logging.getLogger("engines.gazette")
GAZETTE = "https://www.thegazette.co.uk/insolvency/notice/data.json"
CORPORATE = re.compile(r"^24\d\d$")     # corporate insolvency notice codes (25xx personal, 29xx deceased estates: skipped)
KINDS = {"2410": "winding-up petition", "2421": "winding-up order", "2431": "administration", "2432": "administration",
         "2441": "resolution for winding-up", "2442": "resolution for winding-up", "2443": "liquidator appointed",
         "2446": "meeting of creditors", "2450": "notice to creditors", "2452": "liquidator appointed", "2454": "final meeting",
         "2460": "dissolution", "2465": "moratorium", "2407": "administrator appointed"}
SUFFIX = re.compile(r"\b(limited|ltd|plc|llp|l\.l\.p\.|lp|cic|company|co|uk|the|in liquidation|in administration|\(.*?\))\b\.?", re.I)


def norm(name):
    return " ".join(re.findall(r"[a-z0-9α-ω]+", SUFFIX.sub(" ", (name or "").lower())))


def sync_gazette(session, pages=10, per_page=100, transport=None):
    """Latest corporate insolvency notices from The Gazette."""
    from core.models import GazetteNotice
    from ingest.http import client
    have = {k for (k,) in session.query(GazetteNotice.ref).filter(GazetteNotice.source == "uk-gazette")}
    n = 0
    with client(transport, timeout=60) as c:
        for page in range(1, pages + 1):
            r = c.get(GAZETTE, params={"results-page-size": per_page, "results-page": page, "categorycode": "G205010000"})
            if r.status_code != 200:
                break
            for e in r.json().get("entry", []) or []:
                code = str(e.get("f:notice-code") or "")
                ref = (e.get("id") or "").rsplit("/", 1)[-1]
                if not CORPORATE.match(code) or not ref or ref in have:
                    continue
                have.add(ref)
                pub = (e.get("f:publish-date") or e.get("updated") or "")[:10]
                session.add(GazetteNotice(source="uk-gazette", ref=ref, kind=KINDS.get(code, "corporate insolvency"), code=code,
                                          title=(e.get("title") or "")[:400], published=date.fromisoformat(pub) if pub else None,
                                          country="GB", url=f"https://www.thegazette.co.uk/notice/{ref}", parties=[(e.get("title") or "")[:300]],
                                          summary=re.sub(r"<[^>]+>|\s+", " ", e.get("content") or "")[:2000] or None))
                n += 1
            session.commit()
    return n


def courtlistener(session, names, transport=None):
    """US court opinions mentioning watched organisations (needs a free CourtListener token)."""
    from core.models import GazetteNotice
    from ingest.http import client
    tok = config.get("COURTLISTENER_TOKEN")
    if not tok:
        log.info("CourtListener skipped: COURTLISTENER_TOKEN not set")
        return 0
    n = 0
    with client(transport, timeout=60, headers={"Authorization": f"Token {tok}"}) as c:
        for name in names:
            r = c.get("https://www.courtlistener.com/api/rest/v4/search/", params={"q": f'"{name}"', "type": "o", "order_by": "dateFiled desc"})
            if r.status_code != 200:
                continue
            for res in (r.json().get("results") or [])[:20]:
                ref = str(res.get("cluster_id") or res.get("id"))
                if session.query(GazetteNotice.id).filter_by(source="courtlistener", ref=ref).first():
                    continue
                session.add(GazetteNotice(source="courtlistener", ref=ref, kind="court decision", title=(res.get("caseName") or "")[:400],
                                          published=date.fromisoformat(res["dateFiled"][:10]) if res.get("dateFiled") else None, country="US",
                                          url="https://www.courtlistener.com" + (res.get("absolute_url") or ""), parties=[name],
                                          summary=(res.get("court") or "")[:200]))
                n += 1
    session.flush()
    return n


def match(session, notices=None):
    """Attach notices to organisation entities with the same normalised name and country. People are never matched."""
    from core.models import Entity, GazetteNotice
    notices = notices if notices is not None else session.query(GazetteNotice).filter(GazetteNotice.entity_ids.is_(None)).all()
    if not notices:
        return 0
    wanted = {norm(p) for g in notices for p in (g.parties or []) if norm(p)}
    idx = {}
    for e in session.query(Entity).filter(Entity.kind.in_(("company", "public_body"))):
        k = norm(e.canonical_name)
        if k in wanted:
            idx.setdefault((k, e.country), []).append(e.id)
            idx.setdefault((k, None), []).append(e.id)
    n = 0
    for g in notices:
        ids = sorted({i for p in g.parties or [] for i in idx.get((norm(p), g.country), [])})
        g.entity_ids = ids
        n += bool(ids)
    session.flush()
    return n


def alerts(session, notices):
    """Send watchlist alerts for matched notices (core.alerts handles channels and de-duplication)."""
    from core.alerts import dispatch
    sent = 0
    for g in notices:
        for eid in g.entity_ids or []:
            sent += len(dispatch(session, {"type": "gazette_notice", "entity_ids": [eid], "key": f"gazette:{g.source}:{g.ref}:{eid}",
                                           "subject": f"Gazette: {g.title}", "text": f"{g.kind}: {g.title} ({g.published}) {g.url}"}) or [])
    return sent


def recent(session, limit=200, matched_only=False):
    from core.models import GazetteNotice
    q = session.query(GazetteNotice).order_by(GazetteNotice.published.desc().nullslast(), GazetteNotice.id.desc())
    rows = q.limit(limit * 5 if matched_only else limit).all()
    if matched_only:
        rows = [g for g in rows if g.entity_ids][:limit]
    return [{"id": g.id, "source": g.source, "kind": g.kind, "title": g.title, "published": str(g.published) if g.published else None,
             "url": g.url, "entities": g.entity_ids or [], "country": g.country} for g in rows]


__all__ = ["sync_gazette", "courtlistener", "match", "alerts", "recent", "datetime"]
