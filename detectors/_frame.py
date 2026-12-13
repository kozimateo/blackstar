"""One bulk load of contracts/tenders/payments per detector run (cached in ctx), so detectors don't issue a query
per row. Everything is keyed by entity *cluster* ids, so resolved duplicates count as one company."""
from collections import defaultdict
from datetime import date

import numpy as np

from core.models import Amendment, Bid, Contract, Entity, Payment, Tender

COMPETITIVE = {"open", "restricted", "simplified", "dialogue", "innovation", None}
MAX_PLAUSIBLE_EUR = 5e9  # larger single values are publishing errors (e.g. cents typed as euros); ignored


def _v(x):
    return x if x is not None and 0 < x <= MAX_PLAUSIBLE_EUR else None


def frame(session, ctx):
    if "frame" in ctx:
        return ctx["frame"]
    cl = dict(session.query(Entity.id, Entity.cluster_id).all())
    tenders = {}
    for t in session.query(Tender):
        tenders[t.id] = {"id": t.id, "buyer": cl.get(t.buyer_id), "cpv": (t.cpv or "")[:8], "proc": t.procedure,
                         "urgency": t.urgency, "est": _v(t.est_value), "pub": t.publish_date, "deadline": t.deadline_date,
                         "n_bidders": t.n_bidders, "country": t.country, "doc": t.source_doc_id,
                         "title": t.title, "extra": t.extra or {}, "value": _v(t.value_eur)}
    amend = defaultdict(list)
    for a in session.query(Amendment):
        amend[a.contract_id].append(a)
    contracts = []
    for c in session.query(Contract):
        t = tenders.get(c.tender_id) or {}
        contracts.append({"id": c.id, "tender": c.tender_id, "buyer": cl.get(c.buyer_id), "supplier": cl.get(c.supplier_id),
                          "cpv": (c.cpv or t.get("cpv") or "")[:8], "value": _v(c.value_eur), "v0": _v(c.value_initial),
                          "v1": _v(c.value_final), "award": c.award_date or c.sign_date, "sign": c.sign_date,
                          "decision": c.decision_date, "country": c.country or t.get("country"), "doc": c.source_doc_id,
                          "proc": t.get("proc"), "n_bidders": t.get("n_bidders"), "est": t.get("est"),
                          "pub": t.get("pub"), "deadline": t.get("deadline"), "urgency": t.get("urgency"),
                          "amendments": len(amend.get(c.id, [])), "title": c.title, "extra": c.extra or {}})
    payments = [{"id": p.id, "contract": p.contract_id, "payer": cl.get(p.payer_id), "payee": cl.get(p.payee_id),
                 "amount": _v(p.value_eur), "date": p.date, "decision": p.decision_date, "doc": p.source_doc_id}
                for p in session.query(Payment)]
    bids = defaultdict(list)
    for b in session.query(Bid):
        bids[b.tender_id].append({"bidder": cl.get(b.bidder_id), "amount": b.amount, "rank": b.rank, "won": b.won})
    ctx["frame"] = {"tenders": tenders, "contracts": contracts, "payments": payments, "bids": bids, "cluster": cl}
    return ctx["frame"]


def year(d):
    return d.year if isinstance(d, date) else None


def pct(values, q):
    v = [x for x in values if x is not None]
    return float(np.percentile(v, q)) if v else None


def robust_z(x, values):
    v = np.array([y for y in values if y is not None and y > 0], dtype=float)
    if len(v) < 5 or not x or x <= 0:
        return None, None, None
    lv = np.log(v)
    med = float(np.median(lv))
    mad = float(np.median(np.abs(lv - med))) * 1.4826
    if mad == 0:
        return None, med, mad
    return (np.log(x) - med) / mad, med, mad


def docs(*ids):
    return [i for i in ids if i]
