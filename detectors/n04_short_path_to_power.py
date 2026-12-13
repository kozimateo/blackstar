"""N04: ≤ 2 hops (declared or registry links only) from a person holding public office to a winning company."""
from collections import defaultdict

from core.models import Position, Relation
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register

LINKS = ("declared_relative_of", "officer_of", "owner_of")


@register
class N04ShortPathToPower(Detector):
    id, family, version = "N04", "N", "1.0"
    record_types = {"relation", "position", "contract"}
    description = "A public official is one or two declared/registry links away from a company that wins public money"
    innocent_reasons = ["Link may predate the office", "The official may have recused (check minutes)"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cl = F["cluster"]
        adj = defaultdict(set)
        for r in session.query(Relation).filter(Relation.type.in_(LINKS)):
            a, b = cl.get(r.src_id), cl.get(r.dst_id)
            adj[a].add((b, r.type))
            adj[b].add((a, r.type))
        winners = defaultdict(list)
        for c in F["contracts"]:
            if c["supplier"] is not None:
                winners[c["supplier"]].append(c)
        for pos in session.query(Position):
            p, body = cl.get(pos.person_id), cl.get(pos.body_id)
            frontier = {(p, ())}
            for hops in (1, 2):
                nxt = set()
                for node, path in frontier:
                    for nb, typ in adj.get(node, ()):
                        if nb == p or nb in [x for x, _ in path]:
                            continue
                        np_ = path + ((nb, typ),)
                        nxt.add((nb, np_))
                        if nb in winners:
                            same_body = [c for c in winners[nb] if c["buyer"] == body]
                            s = (0.8 if hops == 1 else 0.6) if same_body else (0.6 if hops == 1 else 0.5)
                            cs = same_body or winners[nb]
                            yield {"fingerprint": fingerprint(p, nb), "entity_ids": [p, nb] + [x for x, _ in np_[:-1]],
                                   "strength": s, "value_eur": sum(c["value"] or 0 for c in cs),
                                   "event_date": max((c["award"] for c in cs if c["award"]), default=None),
                                   "metrics": {"hops": hops, "path": [t for _, t in np_], "role": pos.role,
                                               "wins_from_own_body": len(same_body)},
                                   "summary": f"Official ({pos.role}) is {hops} link{'s' if hops > 1 else ''} from a company that "
                                              + ("wins from their own body" if same_body else "wins public contracts")}
                frontier = nxt
