"""EU TED (Tenders Electronic Daily), search API v3 (https://api.ted.europa.eu/v3/notices/search), eForms fields.
Contract notices -> tender (publication + deadline + estimate); award notices -> contract(s) per winner, with the
number of tenders received. Default scope: buyers in Greece and Cyprus (TED_COUNTRIES)."""
import json
import logging
from datetime import date

from core import config
from core.archive import archive_bytes
from core.models import Contract, PublicDecision, Tender
from core.resolve import upsert_entity
from ingest.http import client

API = "https://api.ted.europa.eu/v3/notices/search"
log = logging.getLogger("ingest.ted")
CN_FIELDS = ["publication-number", "notice-type", "publication-date", "procedure-identifier", "procedure-type",
             "procedure-accelerated", "buyer-name", "buyer-identifier", "buyer-country", "buyer-city",
             "classification-cpv", "estimated-value-lot", "deadline-receipt-tender-date-lot", "notice-title"]
CAN_FIELDS = CN_FIELDS[:-3] + ["notice-title", "estimated-value-lot", "tender-value", "result-value-notice",
                               "received-submissions-type-code", "received-submissions-type-val", "winner-name",
                               "winner-identifier", "winner-country", "winner-city", "winner-post-code", "winner-size",
                               "contract-conclusion-date", "winner-decision-date"]
ISO3 = {"GRC": "GR", "CYP": "CY", "DEU": "DE", "FRA": "FR", "ITA": "IT", "ESP": "ES", "BGR": "BG", "ROU": "RO",
        "AUT": "AT", "BEL": "BE", "NLD": "NL", "PRT": "PT", "IRL": "IE", "LUX": "LU", "POL": "PL", "CZE": "CZ",
        "HUN": "HU", "SVK": "SK", "SVN": "SI", "HRV": "HR", "EST": "EE", "LVA": "LV", "LTU": "LT", "FIN": "FI",
        "SWE": "SE", "DNK": "DK", "MLT": "MT", "GBR": "GB", "CHE": "CH", "NOR": "NO", "USA": "US", "TUR": "TR"}
PROC = {"open": "open", "restricted": "restricted", "neg-w-call": "negotiated", "neg-wo-call": "negotiated",
        "comp-dial": "dialogue", "innovation": "innovation", "oth-single": "other", "oth-mult": "other"}


def _first(v):
    if isinstance(v, list):
        return v[0] if v else None
    if isinstance(v, dict):
        for k in ("ell", "eng"):
            if v.get(k):
                return _first(v[k])
        return _first(next(iter(v.values()), None))
    return v


def _d(v):
    s = _first(v)
    try:
        return date.fromisoformat(str(s)[:10]) if s else None
    except ValueError:
        return None


def _num(v):
    try:
        return float(_first(v))
    except (TypeError, ValueError):
        return None


def _buyer(session, n, doc_id):
    name = _first(n.get("buyer-name")) or "Unknown buyer"
    cc = ISO3.get(_first(n.get("buyer-country")) or "", None)
    bid = _first(n.get("buyer-identifier"))
    ids = {"vat": f"{'EL' if cc == 'GR' else cc}{bid}"} if bid and cc and str(bid).isdigit() else None
    return upsert_entity(session, "public_body", name, cc, ids=ids, attrs={"city": (_first(n.get("buyer-city")) or "").lower() or None},
                         source_doc_id=doc_id, reuse_exact_name=True)


def handle(session, n):
    pub = n["publication-number"]
    raw = json.dumps({k: v for k, v in n.items() if k != "links"}, ensure_ascii=False).encode()
    doc = archive_bytes(session, raw, url=f"https://ted.europa.eu/en/notice/-/detail/{pub}", source="ted",
                        content_type="application/json", meta={"publication": pub, "type": n.get("notice-type")})
    buyer = _buyer(session, n, doc.id)
    proc_id = n.get("procedure-identifier") or pub
    cc = ISO3.get(_first(n.get("buyer-country")) or "", None)
    cpv = _first(n.get("classification-cpv"))
    title = _first(n.get("notice-title"))
    key = f"ted:{proc_id}"
    tn = session.query(Tender).filter_by(source_key=key).first() or Tender(source_key=key)
    tn.buyer_id, tn.cpv, tn.country = buyer.id, cpv, cc
    tn.title = tn.title or (title.split(" – ", 2)[-1] if title else None)
    tn.procedure = PROC.get(n.get("procedure-type"), tn.procedure or n.get("procedure-type"))
    tn.urgency = str(n.get("procedure-accelerated")).lower() == "true" or tn.urgency
    est = sum(x for x in (_num([v]) for v in (n.get("estimated-value-lot") or [])) if x) or None
    tn.est_value = tn.est_value or est
    tn.value_eur, tn.currency = tn.value_eur or est, "EUR"
    if n.get("notice-type", "").startswith("cn"):
        tn.publish_date = _d(n.get("publication-date"))
        tn.deadline_date = _d(n.get("deadline-receipt-tender-date-lot")) or tn.deadline_date
        tn.source_doc_id = doc.id
    codes, vals = n.get("received-submissions-type-code") or [], n.get("received-submissions-type-val") or []
    received = [int(v) for c, v in zip(codes, vals) if c == "tenders" and str(v).isdigit()]
    if received:
        tn.n_bidders = max(received)  # tender level: was there any competition at all
        tn.extra = {**(tn.extra or {}), "lot_bidders": received}
    session.add(tn)
    session.flush()
    pd_ = session.get(PublicDecision, f"ted:{pub}") or PublicDecision(id=f"ted:{pub}", source="ted")
    pd_.dtype, pd_.org_id, pd_.issue_date, pd_.subject, pd_.source_doc_id = n.get("notice-type"), buyer.id, _d(n.get("publication-date")), tn.title, doc.id
    pd_.fields = {"value": _num(n.get("result-value-notice")), "winners": n.get("winner-identifier"), "cpv": cpv}
    session.merge(pd_)
    if not n.get("notice-type", "").startswith("can"):
        return tn
    names = n.get("winner-name") or {}
    names = _first([names]) if isinstance(names, dict) else names
    name_list = next(iter((n.get("winner-name") or {}).values()), []) if isinstance(n.get("winner-name"), dict) else (names or [])
    ids, countries = n.get("winner-identifier") or [], n.get("winner-country") or []
    values = [_num([v]) for v in n.get("tender-value") or []]
    conclusion, decision = _d(n.get("contract-conclusion-date")), _d(n.get("winner-decision-date"))
    for i, wname in enumerate(name_list or [None]):
        wid = ids[i] if i < len(ids) else None
        wcc = ISO3.get(countries[i] if i < len(countries) else "", cc)
        sup = None
        if wname or wid:
            vat = f"{'EL' if wcc == 'GR' else wcc}{wid}" if wid and str(wid).replace(" ", "").isalnum() else None
            sup = upsert_entity(session, "company", wname or vat, wcc, ids={"vat": vat} if vat else None,
                                attrs={"city": (_first((n.get("winner-city") or [None])[i:i + 1]) or "").lower() or None,
                                       "size": (n.get("winner-size") or [None] * (i + 1))[i] if i < len(n.get("winner-size") or []) else None},
                                source_doc_id=doc.id, reuse_exact_name=True)
        val = values[i] if i < len(values) else (_num(n.get("result-value-notice")) if i == 0 else None)
        ck = f"ted:{pub}:{i}"
        ct = session.query(Contract).filter_by(source_key=ck).first() or Contract(source_key=ck)
        ct.tender_id, ct.buyer_id, ct.supplier_id, ct.cpv, ct.title = tn.id, buyer.id, sup.id if sup else None, cpv, tn.title
        ct.value_initial, ct.value_final, ct.value_eur, ct.currency = val, ct.value_final or val, val, "EUR"
        ct.award_date, ct.decision_date, ct.sign_date, ct.country, ct.source_doc_id = decision or conclusion, decision, conclusion, cc, doc.id
        ct.extra = {"publication": pub, "lots_winners": len(name_list or [])}
        session.add(ct)
    session.flush()
    return tn


def search(c, query, fields, page=1, limit=100, retries=4):
    import time
    for attempt in range(retries):
        try:
            r = c.post(API, json={"query": query, "fields": fields, "limit": limit, "page": page, "scope": "ALL"})
            if r.status_code in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status()
            break
        except Exception:  # noqa: BLE001
            if attempt == retries - 1:
                raise
            time.sleep(5 * 2 ** attempt)
    j = r.json()
    return j.get("notices") or [], j.get("totalNoticeCount") or 0


def sync(session, since, until=None, countries=None, transport=None, max_pages=None):
    countries = countries or (config.get("TED_COUNTRIES") or "GRC,CYP").split(",")
    until = until or date.today()
    out = {}
    with client(transport, timeout=60, headers={"Content-Type": "application/json"}) as c:
        for nt, fields in (("cn-standard", CN_FIELDS), ("can-standard", CAN_FIELDS)):
            q = (f"buyer-country IN ({' '.join(countries)}) AND notice-type={nt} AND "
                 f"publication-date>={since:%Y%m%d} AND publication-date<={until:%Y%m%d}")
            n, page = 0, 1
            while True:
                notices, total = search(c, q, fields, page)
                for x in notices:
                    try:
                        with session.begin_nested():
                            handle(session, x)
                        n += 1
                    except Exception as e:  # noqa: BLE001
                        log.warning("ted %s failed: %s", x.get("publication-number"), e)
                session.commit()
                if not notices or page * 100 >= min(total, 15000) or (max_pages and page >= max_pages):
                    break
                page += 1
            out[nt] = n
    return out
