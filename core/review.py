"""Review workflow (spec section 8): confirm / dismiss with reason / need data / publish, audit log, and the
two-person rule: nothing that names a person is published until two different reviewers have confirmed it."""
from core.models import AuditLog, Case, ReviewAction, now

REASONS = {"data_error", "legitimate", "duplicate", "other"}
ACTIONS = {"confirm": "confirmed", "dismiss": "dismissed", "need_data": "need_data", "reopen": "reviewing",
           "publish": "published"}


class ReviewError(Exception):
    pass


def confirmers(session, case_id):
    return {a.reviewer for a in session.query(ReviewAction).filter_by(case_id=case_id, action="confirm")}


def act(session, case_id, reviewer, action, reason_code=None, note=None):
    case = session.get(Case, case_id)
    if not case:
        raise ReviewError("no such case")
    if action not in ACTIONS:
        raise ReviewError(f"unknown action {action}")
    if action == "dismiss" and reason_code not in REASONS:
        raise ReviewError(f"dismiss needs a reason: {sorted(REASONS)}")
    if action == "publish":
        if case.status != "confirmed":
            raise ReviewError("only confirmed cases can be published")
        need = 2 if case.names_person else 1
        have = confirmers(session, case_id)
        if len(have) < need:
            raise ReviewError(f"two-person rule: {need} different reviewers must confirm (have {len(have)})")
    if action == "confirm" and case.names_person and reviewer in confirmers(session, case_id):
        raise ReviewError("you already confirmed this case; a second reviewer must confirm")
    session.add(ReviewAction(case_id=case_id, reviewer=reviewer, action=action, reason_code=reason_code, note=note))
    case.status = ACTIONS[action]
    if note:
        case.reviewer_notes = ((case.reviewer_notes or "") + f"\n[{now():%Y-%m-%d} {reviewer}] {note}").strip()
    session.add(AuditLog(actor=reviewer, action=f"case_{action}", object_type="case", object_id=case_id,
                         detail={"reason": reason_code, "note": note}))
    session.flush()
    return case


def labels(session):
    """(case, 1/0) for weight calibration: confirmed/published = 1; dismissed as legitimate or data error = 0."""
    out = []
    for c in session.query(Case).filter(Case.status.in_(("confirmed", "published", "dismissed"))):
        if c.status == "dismissed":
            last = (session.query(ReviewAction).filter_by(case_id=c.id, action="dismiss")
                    .order_by(ReviewAction.at.desc()).first())
            if last and last.reason_code in ("legitimate", "data_error"):
                out.append((c, 0))
        else:
            out.append((c, 1))
    return out


def queue(session, limit=100, status=("new", "reviewing", "need_data")):
    return (session.query(Case).filter(Case.status.in_(status))
            .order_by(Case.priority.desc(), Case.score.desc()).limit(limit).all())
