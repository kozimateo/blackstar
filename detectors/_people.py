"""Helpers for the P (people in power) detectors."""
from collections import defaultdict
from datetime import timedelta

from core.models import Entity, Position, Relation

LINK_TYPES = ("officer_of", "owner_of")


def positions(session, cl):
    out = defaultdict(list)
    for p in session.query(Position):
        out[cl.get(p.person_id)].append(p)
    return out


def linked_companies(session, cl, person_cluster):
    """Companies the person controls directly (officer/owner) or through a *declared* relative. Never inferred family."""
    ids = [e.id for e in session.query(Entity.id).filter_by(cluster_id=person_cluster)]
    direct = {(cl.get(r.dst_id), r.type, None) for r in session.query(Relation).filter(Relation.src_id.in_(ids), Relation.type.in_(LINK_TYPES))}
    rels = [r.src_id for r in session.query(Relation).filter(Relation.dst_id.in_(ids), Relation.type == "declared_relative_of")]
    via = set()
    for r in session.query(Relation).filter(Relation.src_id.in_(rels), Relation.type.in_(LINK_TYPES)):
        via.add((cl.get(r.dst_id), r.type, cl.get(r.src_id)))
    return direct | via


def in_window(d, start, end, years=2):
    if not d:
        return False
    lo = (start - timedelta(days=365 * years)) if start else None
    hi = (end + timedelta(days=365 * years)) if end else None
    return (lo is None or d >= lo) and (hi is None or d <= hi)
