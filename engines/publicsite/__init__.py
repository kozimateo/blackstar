"""Public site: published cases, aggregate statistics, method pages and corrections; journalist lead queue.

Only cases a reviewer published (two reviewers when a person is named) appear publicly. Statistics are aggregates.
Method pages are generated from the detectors themselves (what each checks, its family, its innocent explanations).
Journalists log in with an account of role "journalist": they see confirmed cases (leads) with their evidence and can
claim one to work on it; they cannot confirm, dismiss or publish."""
from collections import Counter
from datetime import datetime

FAMILY = {"T": "Procurement", "C": "Companies", "N": "Networks", "X": "Cross-checks", "E": "Evidence", "P": "Power Map", "L": "Lobbying",
          "SM": "Social media", "G": "Ghost projects", "S": "Subsidies", "PG": "Permits", "BB": "Burn then build", "GW": "Ground movement",
          "V": "Satellite", "F": "Fair Price", "K": "Copy-Paste Consultants", "R": "Promise Ledger", "MG": "Mirror Gap", "EF": "Election Fingerprint",
          "PS": "Profit Shift", "DP": "Offshore Property", "CP": "Claim vs Plume", "DD": "Double Dip", "CR": "Crypto Trail"}


def published(session, limit=100):
    from core.models import Case
    out = []
    for c in session.query(Case).filter(Case.status == "published").order_by(Case.score.desc()).limit(limit):
        out.append({"id": c.id, "summary": c.summary, "tier": c.tier, "families": c.families, "value_eur": c.value_eur,
                    "first_seen": str(c.first_seen)[:10] if c.first_seen else None})
    return out


def case_public(session, case_id):
    """A published case: summary, the checks that fired (with innocent explanations) and their public sources."""
    from core.models import Case, Flag
    from detectors.base import REGISTRY
    c = session.get(Case, case_id)
    if not c or c.status != "published":
        return None
    flags = session.query(Flag).filter(Flag.id.in_(c.flag_ids or [])).all()
    items = []
    for f in flags:
        det = REGISTRY.get(f.detector_id)
        items.append({"check": f.detector_id, "what": getattr(det, "description", ""), "summary": f.summary, "strength": f.strength,
                      "innocent_explanations": list(getattr(det, "innocent_reasons", []) or []), "date": str(f.event_date) if f.event_date else None,
                      "value_eur": f.value_eur})
    return {"id": c.id, "summary": c.summary, "tier": c.tier, "score": c.score, "families": c.families, "value_eur": c.value_eur,
            "checks": items, "corrections": corrections_for(session, c)}


def corrections_for(session, case):
    from core.models import CorrectionRequest
    clusters = case.entity_ids or []
    rows = session.query(CorrectionRequest).filter(CorrectionRequest.status == "published", CorrectionRequest.subject_cluster.in_(clusters)).all() if clusters else []
    return [{"kind": r.kind, "reply": r.public_reply or r.message, "date": str(r.handled_at)[:10] if r.handled_at else None} for r in rows]


def stats(session):
    from sqlalchemy import func
    from core.models import Case, Contract, Entity, Flag, SourceDocument
    fam = Counter(dict(session.query(Flag.family, func.count(Flag.id)).group_by(Flag.family).all()))
    tiers = dict(session.query(Case.tier, func.count(Case.id)).filter(Case.status == "published").group_by(Case.tier).all())
    return {"flags_by_area": sorted(({"area": FAMILY.get(k, k), "code": k, "flags": v} for k, v in fam.items()), key=lambda r: -r["flags"]),
            "flags": sum(fam.values()), "cases_reviewed": session.query(func.count(Case.id)).filter(Case.status.in_(("confirmed", "published", "dismissed"))).scalar(),
            "cases_published": sum(tiers.values()), "published_by_tier": tiers,
            "contracts_read": session.query(func.count(Contract.id)).scalar(), "organisations": session.query(func.count(Entity.id)).filter(Entity.kind != "person").scalar(),
            "source_documents": session.query(func.count(SourceDocument.id)).scalar(), "as_of": datetime.utcnow().strftime("%Y-%m-%d")}


def methods():
    """Every check, grouped by area, from the detector registry."""
    from core.pipeline import load_detectors
    from detectors.base import REGISTRY
    load_detectors()
    by = {}
    for did, d in sorted(REGISTRY.items()):
        fam = getattr(d, "family", "")
        by.setdefault(FAMILY.get(fam, fam), []).append({"id": did, "version": getattr(d, "version", ""), "what": getattr(d, "description", ""),
                                                         "innocent_explanations": list(getattr(d, "innocent_reasons", []) or [])})
    return [{"area": k, "checks": v} for k, v in sorted(by.items())]


def leads(session, limit=100):
    """Confirmed but unpublished cases for journalists, with who has claimed them."""
    from core.models import Case, ReviewAction
    claims = {}
    for a in session.query(ReviewAction).filter(ReviewAction.action == "journalist_claim"):
        claims.setdefault(a.case_id, []).append(a.reviewer)
    out = []
    for c in session.query(Case).filter(Case.status == "confirmed").order_by(Case.priority.desc(), Case.score.desc()).limit(limit):
        out.append({"id": c.id, "summary": c.summary, "tier": c.tier, "families": c.families, "value_eur": c.value_eur, "claimed_by": claims.get(c.id, [])})
    return out


def claim(session, case_id, journalist, note=None):
    from core.models import AuditLog, Case, ReviewAction
    c = session.get(Case, case_id)
    if not c or c.status != "confirmed":
        raise ValueError("only confirmed cases can be claimed")
    session.add(ReviewAction(case_id=case_id, reviewer=journalist, action="journalist_claim", note=note))
    session.add(AuditLog(actor=journalist, action="lead_claim", object_type="case", object_id=case_id, detail={"note": note}))
    session.flush()
    return True
