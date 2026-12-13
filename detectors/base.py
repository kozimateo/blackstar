"""Detector framework: every detector has an id, family, version and the record types it reads. Flags are upserted
by (detector_id, fingerprint) so re-runs update instead of duplicating, and each flag stores the detector version."""
import hashlib
import json

from core.models import Flag, now

REGISTRY = {}


class Detector:
    id = "X00"
    family = "X"
    version = "1.0"
    record_types = set()      # e.g. {"tender", "contract", "bid", "payment", "entity", "relation"}
    description = ""
    innocent_reasons = []
    whole_dataset = False     # True: each run re-derives every flag, so flags not re-found are withdrawn (unless in a case)

    def run(self, session, ctx):
        """Yield dicts: fingerprint, entity_ids, strength, metrics, baseline, evidence_doc_ids, refs, summary,
        value_eur, event_date."""
        raise NotImplementedError


def register(cls):
    REGISTRY[cls.id] = cls()
    return cls


def fingerprint(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def emit(session, det, out):
    fp = out["fingerprint"]
    f = session.query(Flag).filter_by(detector_id=det.id, fingerprint=fp).first()
    fields = dict(entity_ids=sorted({int(e) for e in out.get("entity_ids", []) if e is not None}),
                  refs=out.get("refs"), strength=round(float(out["strength"]), 3), metrics=out.get("metrics"),
                  baseline=out.get("baseline"), evidence_doc_ids=out.get("evidence_doc_ids") or [],
                  innocent_reasons=out.get("innocent_reasons") or det.innocent_reasons, summary=out.get("summary"),
                  value_eur=out.get("value_eur"), event_date=out.get("event_date"), detector_version=det.version)
    if f:
        for k, v in fields.items():
            setattr(f, k, v)
        f.updated_at = now()
    else:
        f = Flag(detector_id=det.id, family=det.family, fingerprint=fp, **fields)
        session.add(f)
    return f


def _withdraw_stale(session, det, seen):
    """Remove this detector's flags that the new run no longer finds (data corrected, method fixed), except flags a
    case already uses: those stay for the reviewers, who see the detector version."""
    from core.models import Case
    in_cases = {int(i) for (ids,) in session.query(Case.flag_ids) for i in (ids or [])}
    for f in session.query(Flag).filter(Flag.detector_id == det.id):
        if f.fingerprint not in seen and f.id not in in_cases:
            session.delete(f)
    session.flush()


def run_detectors(session, ids=None, record_types=None, ctx=None):
    """Run detectors (all, by id, or those reading the given record types). Returns {detector_id: n_flags}."""
    from detectors import _company
    ctx = ctx if ctx is not None else {}
    out = {}
    _company.begin(session)
    try:
        out = _run(session, ids, record_types, ctx)
    finally:
        _company.end()
    return out


def _run(session, ids, record_types, ctx):
    out = {}
    for did, det in sorted(REGISTRY.items()):
        if ids and did not in ids:
            continue
        if record_types and not (det.record_types & set(record_types)):
            continue
        n, seen = 0, set()
        for res in det.run(session, ctx) or ():
            emit(session, det, res)
            seen.add(res["fingerprint"])
            n += 1
        session.flush()
        if det.whole_dataset:
            _withdraw_stale(session, det, seen)
        out[did] = n
    return out
