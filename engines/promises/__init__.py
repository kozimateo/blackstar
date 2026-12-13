"""M6 Promise Ledger: said vs did.

Sources (public statements by governments and officials): GOV.UK press releases (Open Government Licence; the
release lists the ministers and departments), Greek government press releases (primeminister.gr feed, when reachable),
and politicians' public social posts we already hold (M9). Each statement is split into sentences; a promise is kept
only when it is concrete: a commitment word + a delivery verb + (an amount or a count) + (a deadline or a place).
Vague promises are skipped.

Each promise is linked to spending (UK: Contracts Finder OCDS; GR/EU: our TED/Diavgeia contracts and Kohesio projects)
by words of the promise and its place, after the announcement date, then to satellite once building should show.
Status: announced → funded → tendered → contracted → under construction → completed; overdue / abandoned when the
deadline passes first. Flags R01 (deadline passed, nothing funded), R02 (funded, nothing visible), R03 (re-announced)."""
import hashlib
import html as htmlmod
import logging
import re
import time
from datetime import date, timedelta

log = logging.getLogger("engines.promises")
GOVUK = "https://www.gov.uk/api/search.json"
TOPICS = ["new hospitals", "new schools", "new homes", "road", "railway", "bridge", "flood defences", "prison places",
          "nurses", "police officers", "electric vehicle chargers", "broadband", "trees", "GP surgeries", "station"]

COMMIT_EN = re.compile(r"\b(?:will|we'll|shall|is set to|are set to|pledge[sd]?|pledging|commit(?:s|ted)? to|promis(?:e|es|ed|ing) to|"
                       r"plans? to|aims? to|to be (?:built|delivered|opened|completed|created|recruited|installed))\b", re.I)
ACTION_EN = re.compile(r"\b(?:build|built|construct\w*|deliver\w*|open\w*|creat\w*|recruit\w*|hire|hiring|upgrad\w*|refurbish\w*|"
                       r"fund(?:ed|ing)?|invest\w*|install\w*|plant\w*|repair\w*|fix\w*|electrif\w*|extend\w*|complet\w*|rebuild\w*|replace\w*)\b", re.I)
AMOUNT = re.compile(r"(£|€|\$|EUR\s?|GBP\s?)\s?(\d[\d,.]*)\s*(billion|bn|million|m\b|εκατ\.?|εκατομμύρια|δισ\.?)?|"
                    r"(\d[\d.,]*)\s*(εκατ\.?|εκατομμύρια|δισ\.?)\s*(?:ευρώ|€)", re.I)
COUNT_EN = re.compile(r"\b(\d[\d,.]*\s*(?:million|m)?)\s+(?:new\s+|more\s+|extra\s+|additional\s+|affordable\s+|social\s+)?(homes|houses|hospitals|schools|nurses|doctors|teachers|"
                      r"police officers|officers|beds|places|miles|km|kilometres|trees|chargers|stations|bridges|classrooms|surgeries|"
                      r"apprenticeships|jobs|rail lines|buses|prisons|units)\b", re.I)
DEADLINE_EN = re.compile(r"\b(?:by|before|in|from)\s+(?:the\s+)?(?:(end|start|middle)\s+of\s+)?(?:(spring|summer|autumn|winter)\s+)?((?:19|20)\d\d)\b|"
                         r"\bwithin\s+(a|one|two|three|four|five|\d+)\s+years?\b|\b(?:in|by\s+the\s+end\s+of|over)\s+(?:this|the|the\s+next)\s+parliament\b", re.I)
PLACE_EN = re.compile(r"\b(?:in|at|across|for)\s+((?:[A-Z][a-zA-Z'-]+)(?:\s+(?:[A-Z][a-zA-Z'-]+|upon|on|and))*)")
NOT_PLACE = {"The", "This", "These", "Government", "Prime", "Minister", "Secretary", "January", "February", "March", "April", "May",
             "June", "July", "August", "September", "October", "November", "December", "England", "Britain", "UK", "NHS", "Labour",
             "Conservative", "Parliament", "Budget", "Spending", "Plan", "Change", "Our", "We", "It", "A", "An"}
# Greek
COMMIT_EL = re.compile(r"\bθα\s+(?:κατασκευα\w+|δημιουργη\w+|ολοκληρω\w+|παραδο\w+|χρηματοδοτη\w+|ξεκινη\w+|αναβαθμ\w+|"
                       r"ανεγερθ\w+|προσληφθ\w+|προσλαβ\w+|επεκτα\w+|ανακαινισ\w+|λειτουργη\w+|εγκατασταθ\w+|γινει|γινουν|δοθ\w+)", re.I)
DEADLINE_EL = re.compile(r"(?:εως|μεχρι|ως)\s+(?:το\s+)?(?:(τελος|αρχες|μεσα)\s+(?:του\s+)?)?((?:19|20)\d\d)", re.I)
COUNT_EL = re.compile(r"\b(\d[\d.]*)\s+(?:νε\w+\s+)?(σχολεια|νοσοκομεια|κατοικιες|κλινες|γιατρους|νοσηλευτες|χιλιομετρα|χλμ|σταθμους|δεντρα|θεσεις)", re.I)


def _plain(s):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
NOT_PROMISE = re.compile(r"\bwill\s+(?:bring together|hear|meet|visit|attend|speak|discuss|set out|consider|look at|explore|host|"
                        r"showcase|celebrate|outline|announce|publish|consult|review)\b|\bfollowing (?:an|a|the) (?:investigation|enforcement)|"
                        r"\benforcement undertaking\b|\bfined?\b|\bpenalt|\bfollowing (?:several |a number of )?(?:unauthori[sz]ed|breach|pollution|incidents?)", re.I)
WORDNUM = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
STOP = set("the a an of to and in for on at by with from will be is are new more our we this that their its it as".split())


def _html_text(h):
    h = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h or "")
    h = re.sub(r"(?i)</(p|li|h\d|div|br)>", "\n", h)
    return htmlmod.unescape(re.sub(r"<[^>]+>", " ", h))


def _sentences(text):
    text = re.sub(r"[ \t]+", " ", text)
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+(?=[A-ZΑ-Ω\"'“£€$0-9])|\n+", text) if 40 <= len(s.strip()) <= 600]


def _deadline(m, said):
    if not m:
        return None
    g = m.groups()
    if m.re is DEADLINE_EL:
        part, y = g[0], int(g[1])
        return date(y, 6, 30) if part in ("μέσα",) else date(y, 3, 31) if part == "αρχές" else date(y, 12, 31)
    part, season, y, within = g[0], g[1], g[2], g[3]
    if y:
        y = int(y)
        if season:
            return date(y, {"spring": 5, "summer": 8, "autumn": 11, "winter": 12}[season.lower()], 28)
        return date(y, 3, 31) if (part or "").lower() == "start" else date(y, 6, 30) if (part or "").lower() == "middle" else date(y, 12, 31)
    if within:
        n = WORDNUM.get(within.lower(), int(within) if within.isdigit() else 1)
        return said + timedelta(days=365 * n)
    return said + timedelta(days=365 * 5)  # end of this parliament (approximation, marked in the record)


def _amount(m):
    if not m:
        return None, None
    if m.group(2):
        cur = {"£": "GBP", "€": "EUR", "$": "USD"}.get(m.group(1).strip(), m.group(1).strip().upper()[:3])
        raw, mult = m.group(2), (m.group(3) or "").lower()
    else:
        cur, raw, mult = "EUR", m.group(4), (m.group(5) or "").lower()
    raw = raw.rstrip(".,")
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):
        v = float(re.sub(r"[.,]", "", raw))
    else:
        v = float(raw.replace(",", "")) if "," in raw and "." in raw else float(raw.replace(",", "."))
    v *= 1e9 if mult in ("billion", "bn", "δισ", "δισ.") else 1e6 if mult in ("million", "m", "εκατ", "εκατ.", "εκατομμύρια") else 1
    return v, cur


def extract(text, said, lang="en"):
    """Concrete promises in a statement: [{what, quote, amount, currency, count, count_noun, deadline, place}]."""
    out = []
    for s in _sentences(text):
        if lang == "el":
            ps = _plain(s)
            if not COMMIT_EL.search(ps):
                continue
            dl, cnt = DEADLINE_EL.search(ps), COUNT_EL.search(ps)
        else:
            if not (COMMIT_EN.search(s) and ACTION_EN.search(s)) or NOT_PROMISE.search(s):
                continue
            dl, cnt = DEADLINE_EN.search(s), COUNT_EN.search(s)
        am = AMOUNT.search(s)
        places = [p.strip() for p in PLACE_EN.findall(s) if p.split()[0] not in NOT_PLACE] if lang == "en" else []
        if not (am or cnt) or not (dl or places):
            continue  # vague: no measurable size, or neither a deadline nor a place
        amount, cur = _amount(am)
        deadline = _deadline(dl, said)
        if deadline and deadline < said:      # "announced in 2016" is a past reference, not a deadline
            deadline, dl = None, None
            if not places:
                continue
        out.append({"quote": s, "what": _what(s), "amount": amount, "currency": cur, "count": _count(cnt.group(1)) if cnt else None,
                    "count_noun": cnt.group(2).lower() if cnt else None, "deadline": deadline,
                    "deadline_text": dl.group(0) if dl else None, "place": places[0][:120] if places else None})
    return out


def _what(s):
    """Short description: the sentence, trimmed."""
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= 220 else s[:217].rsplit(" ", 1)[0] + "…"


def _count(raw):
    raw = raw.strip().lower()
    mult = 1e6 if raw.endswith(("million", "m")) else 1
    raw = re.sub(r"\s*(million|m)$", "", raw)
    if mult > 1:
        return float(raw.replace(",", "")) * mult
    return float(re.sub(r"[.,]", "", raw))


def _keywords(text):
    return {w for w in re.findall(r"[a-zα-ωά-ώ]{4,}", text.lower()) if w not in STOP}


# ---------------------------------------------------------------- ingest
def govuk(session, topics=None, since="2019-01-01", per_topic=100, transport=None, pause=0.3, until=None):
    """GOV.UK press releases that mention the topics → statements → promises. Returns counts."""
    from core.models import Promise, TextDoc
    from ingest.http import client
    n_st = n_pr = 0
    with client(transport, timeout=60) as c:
        for topic in topics or TOPICS:
            r = c.get(GOVUK, params={"filter_content_store_document_type": "press_release", "q": topic, "count": per_topic,
                                     "order": "-public_timestamp", "filter_public_timestamp": f"from:{since}" + (f",to:{until}" if until else ""),
                                     "fields": "title,link,public_timestamp,people,organisations,description"})
            if r.status_code != 200:
                log.info("gov.uk search %s: HTTP %s", topic, r.status_code)
                continue
            for res in r.json().get("results", []):
                key = "govuk:" + res["link"] if len(res["link"]) < 150 else "govuk:#" + hashlib.sha256(res["link"].encode()).hexdigest()[:40]
                if session.query(TextDoc.id).filter_by(source_key=key).first():
                    continue
                time.sleep(pause)
                cr = c.get("https://www.gov.uk/api/content" + res["link"])
                if cr.status_code != 200:
                    continue
                body = _html_text((cr.json().get("details") or {}).get("body"))
                said = date.fromisoformat(res["public_timestamp"][:10])
                people = [p.get("title") for p in res.get("people") or []]
                orgs = [o.get("acronym") or o.get("title") for o in res.get("organisations") or []]
                td = TextDoc(source_key=key, kind="statement", ref=",".join(orgs)[:120], title=res.get("title"), date=said, lang="en",
                             text=body[:200_000], url="https://www.gov.uk" + res["link"])
                session.add(td)
                session.flush()
                n_st += 1
                for i, p in enumerate(extract(body, said)):
                    session.add(Promise(source_key=f"{key}#{i}", statement_id=td.id, country="GB", who=", ".join(people)[:300] or None,
                                        org=", ".join(orgs)[:200] or None, said=said, url=td.url, **_fields(p)))
                    n_pr += 1
            session.commit()
    return {"statements": n_st, "promises": n_pr}


def _fields(p):
    return {"what": p["what"][:400], "quote": p["quote"][:1200], "amount": p["amount"], "currency": p["currency"], "count": p["count"],
            "count_noun": p["count_noun"], "deadline": p["deadline"], "deadline_text": (p["deadline_text"] or "")[:60] or None,
            "place": p["place"], "status": "announced"}


def add_statement(session, text, said, who=None, org=None, country=None, url=None, lang=None, title=None):
    """Any public statement (speech transcript, manifesto page, official post) → promises."""
    from core.models import Promise, TextDoc
    lang = lang or ("el" if len(re.findall(r"[α-ω]", text.lower())) > len(re.findall(r"[a-z]", text.lower())) else "en")
    key = "stmt:" + hashlib.sha256((url or "") .encode() + text[:5000].encode()).hexdigest()[:32]
    td = session.query(TextDoc).filter_by(source_key=key).first()
    if td:
        return td, []
    td = TextDoc(source_key=key, kind="statement", ref=(org or "")[:120], title=title, date=said, lang=lang, text=text[:200_000], url=url)
    session.add(td)
    session.flush()
    out = []
    for i, p in enumerate(extract(text, said, lang)):
        pr = Promise(source_key=f"{key}#{i}", statement_id=td.id, country=country, who=who, org=org, said=said, url=url, **_fields(p))
        session.add(pr)
        out.append(pr)
    session.flush()
    return td, out


# ---------------------------------------------------------------- linking and status
def _cf_search(c, kw, frm, to, stage):
    r = c.get("https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search",
              params={"publishedFrom": f"{frm}T00:00:00", "publishedTo": f"{to}T23:59:59", "stages": stage, "keyword": kw, "limit": 20})
    if r.status_code != 200:
        return []
    return r.json().get("releases") or []


def link_uk(session, pr, transport=None):
    """Contracts Finder tenders/awards after the announcement whose title shares the promise's words and place."""
    from ingest.http import client
    words = sorted(_keywords(pr.what) - {"build", "will", "deliver", "new", "fund", "funding", "invest", "million", "billion"}, key=len, reverse=True)[:3]
    if not words:
        return []
    kw = " ".join(words[:2]) + (f" {pr.place.split()[0]}" if pr.place else "")
    links = []
    with client(transport, timeout=60) as c:
        for stage in ("tender", "award"):
            for rel in _cf_search(c, kw, pr.said.isoformat(), date.today().isoformat(), stage):
                t = rel.get("tender") or {}
                title = t.get("title") or ""
                overlap = len(_keywords(title) & _keywords(pr.what + " " + (pr.place or "")))
                if overlap < 2:
                    continue
                val = (t.get("value") or {}).get("amount")
                links.append({"kind": "tendered" if stage == "tender" else "contracted", "title": title[:200], "date": (rel.get("date") or "")[:10],
                              "value": val, "buyer": ((rel.get("buyer") or {}).get("name")), "ref": rel.get("ocid"),
                              "url": f"https://www.contractsfinder.service.gov.uk/Notice/{(rel.get('id') or '').split('-')[-1]}" if rel.get("id") else None,
                              "overlap": overlap})
            time.sleep(0.5)
    return links


def link_eu(session, pr):
    """Our own contracts (TED/Diavgeia) and Kohesio projects after the announcement that share words and the place."""
    from core.models import Contract, ProjectSite
    kws = _keywords(pr.what + " " + (pr.place or ""))
    links = []
    if not kws:
        return links
    q = session.query(Contract).filter(Contract.award_date >= pr.said)
    if pr.country:
        q = q.filter(Contract.country == pr.country)
    for ct in q.limit(20000):
        ov = len(_keywords(ct.title or "") & kws)
        if ov >= 3:
            links.append({"kind": "contracted", "title": (ct.title or "")[:200], "date": str(ct.award_date), "value": ct.value_eur, "ref": f"contract:{ct.id}", "overlap": ov})
    for ps in session.query(ProjectSite).filter(ProjectSite.start_date >= pr.said - timedelta(days=365)).limit(20000):
        ov = len(_keywords(ps.name or "") & kws)
        if ov >= 3:
            links.append({"kind": "funded", "title": (ps.name or "")[:200], "date": str(ps.start_date), "value": ps.funded_amount,
                          "ref": f"site:{ps.id}", "overlap": ov, "lat": ps.lat, "lon": ps.lon})
    return sorted(links, key=lambda x: -x["overlap"])[:15]


ORDER = ["announced", "funded", "tendered", "contracted", "under_construction", "completed"]


def update_status(pr, today=None):
    today = today or date.today()
    best = "announced"
    for lk in pr.links or []:
        if ORDER.index(lk["kind"]) > ORDER.index(best):
            best = lk["kind"]
    sat = pr.sat_check or {}
    if sat.get("built") and ORDER.index(best) >= ORDER.index("contracted"):
        best = "under_construction"
    if (pr.extra or {}).get("completed"):
        best = "completed"
    if pr.deadline and pr.deadline < today and best != "completed":
        best = "abandoned" if best == "announced" and pr.deadline < today - timedelta(days=365) else "overdue"
    if best != pr.status:
        pr.status_history = (pr.status_history or []) + [{"status": best, "on": today.isoformat()}]
        pr.status = best
    return best


def cluster_reannouncements(session, min_jaccard=0.45):
    """Group the same promise announced again (same department or person, similar words, same size or place)."""
    from core.models import Promise
    prs = session.query(Promise).order_by(Promise.said).all()
    sig = {p.id: _keywords(p.what) for p in prs}
    parent = {p.id: p.id for p in prs}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    by_org = {}
    for p in prs:
        by_org.setdefault((p.country, (p.org or p.who or "").split(",")[0]), []).append(p)
    for group in by_org.values():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if a.statement_id == b.statement_id:
                    continue
                same_size = (a.count and a.count == b.count and a.count_noun == b.count_noun) or (a.amount and b.amount and abs(a.amount - b.amount) / max(a.amount, b.amount) < 0.05)
                if not same_size:
                    continue
                sa, sb = sig[a.id], sig[b.id]
                if sa and sb and len(sa & sb) / len(sa | sb) >= min_jaccard * (0.6 if same_size else 1):
                    parent[find(b.id)] = find(a.id)
    groups = {}
    for p in prs:
        groups.setdefault(find(p.id), []).append(p)
    n = 0
    for root, ps in groups.items():
        for p in ps:
            p.cluster_id = root
            p.times_announced = len({x.said for x in ps})
        n += len(ps) > 1
    session.flush()
    return n


def scorecard(session, by="org", country=None):
    from core.models import Promise
    q = session.query(Promise)
    if country:
        q = q.filter(Promise.country == country)
    out = {}
    for p in q:
        k = (p.org if by == "org" else p.who) or "unknown"
        for name in [x.strip() for x in k.split(",")][:1]:
            d = out.setdefault(name, {"name": name, "promises": 0, **{s: 0 for s in ORDER + ["overdue", "abandoned"]}, "reannounced": 0})
            d["promises"] += 1
            d[p.status] = d.get(p.status, 0) + 1
            d["reannounced"] += (p.times_announced or 1) > 1
    return sorted(out.values(), key=lambda d: -d["promises"])


def reextract(session):
    """Re-run extraction on every stored statement (after the patterns improve); keeps links of unchanged promises."""
    from core.models import Promise, TextDoc
    old = {p.source_key: p for p in session.query(Promise)}
    keep, n = set(), 0
    for td in session.query(TextDoc).filter(TextDoc.kind == "statement"):
        prev = [p for k, p in old.items() if p.statement_id == td.id]
        meta = prev[0] if prev else None
        for i, d in enumerate(extract(td.text, td.date, td.lang or "en")):
            key = f"{td.source_key}#{i}"
            p = old.get(key)
            if p is None or p.quote[:200] != d["quote"][:200]:
                if p is not None:
                    session.delete(p)
                    session.flush()
                p = Promise(source_key=key, statement_id=td.id, country=meta.country if meta else ("GB" if td.source_key.startswith("govuk") else None),
                            who=meta.who if meta else None, org=(meta.org if meta else td.ref), said=td.date, url=td.url, **_fields(d))
                session.add(p)
                n += 1
            keep.add(key)
    for k, p in old.items():
        if k not in keep:
            session.delete(p)
    session.flush()
    return {"new_or_changed": n, "kept": len(keep), "removed": len(set(old) - keep)}
