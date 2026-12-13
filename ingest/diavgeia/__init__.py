"""Diavgeia (Greece): every public decision, via the open-data API (https://diavgeia.gov.gr/opendata).

Decision types used:
  Δ.2.1 tender summary (διακήρυξη)         -> tender
  Δ.1   direct award (ανάθεση)              -> tender(procedure=direct) + contract
  Δ.2.2 award after competition (κατακύρωση) -> contract
  Β.2.1 expense approval (έγκριση δαπάνης)  -> public_decision (approval date for T08/T14)
  Β.2.2 payment (οριστικοποίηση πληρωμής)   -> payment (business payees only)
Private individuals (salaries, allowances, refunds) are never stored: payees without a legal form are skipped,
unless they are already a contract supplier (sole traders who won public contracts)."""
import hashlib
import json
import logging
from datetime import date, datetime, timedelta, timezone

from core import normalize as N
from core.archive import archive_bytes
from core.models import Contract, Entity, Identifier, Payment, PublicDecision, Tender, now
from core.resolve import upsert_entity
from ingest.http import client, get

API = "https://diavgeia.gov.gr/opendata"
log = logging.getLogger("ingest.diavgeia")
TYPES = ["Δ.2.1", "Δ.1", "Δ.2.2", "Β.2.1", "Β.2.2"]
PROCEDURE = {"ανοιχτή": "open", "ανοικτή": "open", "κλειστή": "restricted", "διαπραγμάτευση": "negotiated",
             "ανταγωνιστικός διάλογος": "dialogue", "συνοπτικός": "simplified", "απευθείας": "direct",
             "καινοτομ": "innovation", "δυναμικ": "dynamic"}
_ORGS = {}


def _date(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone(timedelta(hours=2))).date() if ms else None


def _ts(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).replace(tzinfo=None) if ms else None


def _proc(text):
    t = (text or "").lower()
    return next((v for k, v in PROCEDURE.items() if k in t), "other" if t else None)


def org(session, c, uid):
    if uid in _ORGS:
        return session.get(Entity, _ORGS[uid])
    hit = session.query(Entity).join(Identifier, Identifier.entity_id == Entity.id) \
        .filter(Identifier.scheme == "diavgeia_org", Identifier.value == str(uid)).first()
    if not hit:
        r = get(c, f"{API}/organizations/{uid}.json", ok=(200, 404))
        o = r.json() if r.status_code == 200 else {"label": f"Diavgeia org {uid}"}
        ids = {"diavgeia_org": str(uid)}
        if o.get("vatNumber"):
            ids["vat"] = f"EL{o['vatNumber']}"
        hit = upsert_entity(session, "public_body", o.get("label") or str(uid), "GR", ids=ids,
                            attrs={"category": o.get("category"), "supervisor": o.get("supervisorLabel"),
                                   "website": o.get("website"), "latin_name": o.get("latinName")})
    _ORGS[uid] = hit.id
    return hit


def _party(session, p, doc_id, must_be_business=True):
    """A supplier/payee from {afm, name}. Returns Entity or None (private individual -> None)."""
    if not p:
        return None
    name, afm = (p.get("name") or "").strip(), (p.get("afm") or "").strip()
    if not name and not afm:
        return None
    cc = (p.get("afmCountry") or "EL").upper()
    vat = f"{'EL' if cc in ('EL', 'GR') else cc}{afm}" if afm else None
    if must_be_business and not N.looks_like_business(name):
        known = vat and session.query(Identifier).filter_by(scheme="vat", value=vat).first()
        if not known:
            return None
    attrs = {} if N.looks_like_business(name) else {"sole_trader": True}
    return upsert_entity(session, "company", name or vat, "GR" if cc in ("EL", "GR") else cc[:2],
                         ids={"vat": vat} if vat else None, attrs=attrs, source_doc_id=doc_id, reuse_exact_name=True)


def _decision_row(session, d, org_e, doc_id, amount=None, fields=None):
    pid = f"diavgeia:{d['ada']}"
    row = session.get(PublicDecision, pid) or PublicDecision(id=pid, source="diavgeia")
    row.dtype, row.org_id, row.issue_date = d.get("decisionTypeId"), org_e.id if org_e else None, _date(d.get("issueDate"))
    row.published_at, row.subject, row.amount = _ts(d.get("publishTimestamp")), (d.get("subject") or "")[:2000], amount
    ex = d.get("extraFieldValues") or {}
    rel = [x if isinstance(x, str) else x.get("ada") for x in (ex.get("relatedDecisions") or []) if x]
    for k in ("relatedEkgrisiDapanis", "relatedAnalipsiYpoxreosis", "textRelatedADA"):
        v = ex.get(k)
        rel += [v] if isinstance(v, str) else [x if isinstance(x, str) else (x or {}).get("ada") for x in (v or [])]
    row.related = sorted({r for r in rel if r})
    row.version_id, row.source_doc_id = d.get("versionId"), doc_id
    row.fields = fields or {}
    row.fields_hash = hashlib.sha256(json.dumps(row.fields, sort_keys=True, default=str).encode()).hexdigest()
    row.last_checked = now()
    session.merge(row)
    return row


def comparable_fields(d):
    """The fields M4 watches for silent edits."""
    ex = d.get("extraFieldValues") or {}
    amt = (ex.get("awardAmount") or ex.get("estimatedAmount") or ex.get("amountWithVAT") or {}).get("amount")
    people = sorted((p or {}).get("afm") or (p or {}).get("name") or "" for p in (ex.get("person") or []))
    # payees can be private individuals: keep only a hash of their tax numbers (enough to detect a change)
    payee_afms = sorted(((s or {}).get("sponsorAFMName") or {}).get("afm") or "" for s in (ex.get("sponsor") or []))
    payees = [hashlib.sha256("|".join(payee_afms).encode()).hexdigest()[:16]] if payee_afms else []
    pay_amt = round(sum(((s or {}).get("expenseAmount") or {}).get("amount") or 0 for s in (ex.get("sponsor") or [])), 2)
    return {"subject": (d.get("subject") or "").strip(), "issue_date": str(_date(d.get("issueDate"))),
            "amount": amt if amt is not None else (pay_amt or None), "suppliers": people or payees or None,
            "cpv": sorted(ex.get("cpv") or []) or None, "signers": sorted(d.get("signerIds") or []),
            "doc_hash": ex.get("decisionDocumentHash"), "status": d.get("status")}


def redact(d):
    """Copy of a decision with private individuals (payees without a legal form) removed, for our archive."""
    d = json.loads(json.dumps(d))
    for s in ((d.get("extraFieldValues") or {}).get("sponsor") or []):
        p = (s or {}).get("sponsorAFMName") or {}
        if p and not N.looks_like_business(p.get("name") or ""):
            s["sponsorAFMName"] = {"redacted": "private individual"}
    return d


def handle(session, c, d):
    ada, t = d["ada"], d.get("decisionTypeId")
    raw = json.dumps(redact(d) if t in ("Β.2.1", "Β.2.2") else d, ensure_ascii=False).encode()
    doc = archive_bytes(session, raw, url=f"https://diavgeia.gov.gr/luminapi/api/decisions/{ada}", source="diavgeia",
                        content_type="application/json", meta={"ada": ada, "type": t, "version": d.get("versionId")})
    o = org(session, c, d["organizationId"]) if d.get("organizationId") else None
    ex = d.get("extraFieldValues") or {}
    issue = _date(d.get("issueDate"))
    f = comparable_fields(d)
    if t == "Δ.2.1":
        est = (ex.get("estimatedAmount") or {}).get("amount")
        key = f"diavgeia:{ada}"
        tn = session.query(Tender).filter_by(source_key=key).first() or Tender(source_key=key)
        tn.buyer_id, tn.title, tn.cpv = o.id if o else None, d.get("subject"), (ex.get("cpv") or [None])[0]
        tn.procedure, tn.est_value, tn.currency = _proc(ex.get("contestProgressType")), est, "EUR"
        tn.value_eur, tn.publish_date, tn.country, tn.source_doc_id = est, issue, "GR", doc.id
        tn.extra = {"adam": ex.get("adam"), "criterion": ex.get("manifestSelectionCriterion"),
                    "contract_type": ex.get("manifestContractType"), "cpvs": ex.get("cpv")}
        session.add(tn)
        _decision_row(session, d, o, doc.id, est, f)
    elif t in ("Δ.1", "Δ.2.2"):
        amt = (ex.get("awardAmount") or {}).get("amount")
        persons = ex.get("person") or []
        sup = _party(session, persons[0], doc.id, must_be_business=False) if persons else None
        tender_id = None
        rel = _decision_row(session, d, o, doc.id, amt, f).related or []
        if t == "Δ.1":
            tk = f"diavgeia:direct:{ada}"
            tn = session.query(Tender).filter_by(source_key=tk).first() or Tender(source_key=tk)
            tn.buyer_id, tn.title, tn.cpv, tn.procedure = o.id if o else None, d.get("subject"), (ex.get("cpv") or [None])[0], "direct"
            tn.est_value, tn.value_eur, tn.publish_date, tn.country, tn.source_doc_id = None, amt, issue, "GR", doc.id
            tn.n_bidders = 1
            session.add(tn)
            session.flush()
            tender_id = tn.id
        else:
            for r in rel:
                tn = session.query(Tender).filter_by(source_key=f"diavgeia:{r}").first()
                if tn:
                    tender_id = tn.id
                    break
        key = f"diavgeia:{ada}"
        ct = session.query(Contract).filter_by(source_key=key).first() or Contract(source_key=key)
        ct.tender_id, ct.buyer_id, ct.supplier_id = tender_id, o.id if o else None, sup.id if sup else None
        ct.title, ct.cpv, ct.value_initial = d.get("subject"), (ex.get("cpv") or [None])[0], amt
        ct.value_final = ct.value_final or amt
        ct.currency, ct.value_eur, ct.award_date, ct.decision_date = "EUR", amt, issue, issue
        ct.country, ct.source_doc_id = "GR", doc.id
        ct.extra = {"adam": ex.get("adam"), "type": t, "assignment": ex.get("assignmentType"), "cpvs": ex.get("cpv"),
                    "n_suppliers": len(persons), "related": rel, "published": str(_ts(d.get("publishTimestamp")))}
        session.add(ct)
    elif t == "Β.2.1":
        amt = round(sum(((s or {}).get("expenseAmount") or {}).get("amount") or 0 for s in ex.get("sponsor") or []), 2)
        _decision_row(session, d, o, doc.id, amt, f)
    elif t == "Β.2.2":
        row = _decision_row(session, d, o, doc.id, None, f)
        approvals = [session.get(PublicDecision, f"diavgeia:{r}") for r in row.related or []]
        approval_date = min((a.issue_date for a in approvals if a and a.dtype == "Β.2.1" and a.issue_date), default=None)
        linked = None
        for r in row.related or []:
            linked = session.query(Contract).filter_by(source_key=f"diavgeia:{r}").first()
            if linked:
                break
        for i, s in enumerate(ex.get("sponsor") or []):
            payee = _party(session, (s or {}).get("sponsorAFMName"), doc.id, must_be_business=True)
            if not payee:
                continue  # private individual: never stored
            amt = ((s or {}).get("expenseAmount") or {}).get("amount")
            key = f"diavgeia:{ada}:{i}"
            p = session.query(Payment).filter_by(decision_ref=key).first() or Payment(decision_ref=key)
            p.payer_id, p.payee_id, p.amount, p.currency, p.value_eur = o.id if o else None, payee.id, amt, "EUR", amt
            p.date, p.decision_date, p.source_doc_id = issue, approval_date, doc.id
            p.contract_id = linked.id if linked and linked.supplier_id == payee.id else None
            session.add(p)
    session.flush()


def search(c, dtype, since, until, page=0, size=500, by="submission", org=None):
    params = {"type": dtype, "size": size, "page": page}
    if org:
        params["org"] = org
    if by == "submission":
        params.update({"from_date": since.isoformat(), "to_date": until.isoformat()})
    else:
        params.update({"from_issue_date": since.isoformat(), "to_issue_date": until.isoformat()})
    j = get(c, f"{API}/search.json", params=params).json()
    return j.get("decisions") or [], (j.get("info") or {}).get("total", 0)


def sync(session, since, until=None, types=TYPES, transport=None, max_pages=None, by="submission", commit_every=500, org=None):
    """Incremental (by submission date) or backfill (by issue date). Returns {type: n}."""
    until = until or date.today()
    out = {}
    with client(transport, timeout=60) as c:
        for t in types:
            n, page = 0, 0
            while True:
                decs, total = search(c, t, since, until, page, by=by, org=org)
                for d in decs:
                    try:
                        with session.begin_nested():
                            handle(session, c, d)
                        n += 1
                    except Exception as e:  # noqa: BLE001 - one bad record must not stop the run
                        log.warning("diavgeia %s %s failed: %s", t, d.get("ada"), e)
                    if n % commit_every == 0:
                        session.commit()
                page += 1
                if not decs or page * 500 >= total or (max_pages and page >= max_pages):
                    break
            session.commit()
            out[t] = n
    return out


def sync_window(session, start, end, types=TYPES, transport=None, commit_every=500):
    """Incremental by submission time (hour precision) via the advanced search endpoint."""
    out = {}
    with client(transport, timeout=60) as c:
        for t in types:
            q = (f'submissionTimestamp:[DT({start:%Y-%m-%dT%H:%M:%S}) TO DT({end:%Y-%m-%dT%H:%M:%S})] AND '
                 f'decisionTypeUid:"{t}" AND issueDate:[DT(2000-01-01T00:00:00) TO DT({end:%Y-%m-%dT23:59:59})]')
            n, page = 0, 0
            while True:
                j = get(c, f"{API}/search/advanced.json", params={"q": q, "page": page, "size": 500}).json()
                decs, total = j.get("decisions") or [], (j.get("info") or {}).get("total", 0)
                for d in decs:
                    try:
                        with session.begin_nested():
                            handle(session, c, d)
                        n += 1
                    except Exception as e:  # noqa: BLE001
                        log.warning("diavgeia %s %s failed: %s", t, d.get("ada"), e)
                    if n % commit_every == 0:
                        session.commit()
                page += 1
                if not decs or page * 500 >= total:
                    break
            session.commit()
            out[t] = n
    return out


def fetch_decision(ada, transport=None):
    """Live record for one ADA (for M4). Returns (status_code, json or None)."""
    with client(transport) as c:
        r = get(c, f"{API}/decisions/{ada}.json", ok=(200, 404, 410))
    return r.status_code, (r.json() if r.status_code == 200 else None)
