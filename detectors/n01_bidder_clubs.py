"""N01: bidder clubs: Leiden communities on each buyer's co-bidding graph; a club that wins far more often when its
members bid together than its members win on their own."""
from collections import defaultdict
from itertools import combinations

import igraph as ig

from detectors._frame import frame
from detectors.base import Detector, fingerprint, register


@register
class N01BidderClubs(Detector):
    id, family, version = "N01", "N", "1.1"
    record_types = {"bid"}
    description = "A group of companies that keep bidding together at one buyer and almost always win"
    innocent_reasons = ["Small regional market with few qualified firms"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        per_buyer = defaultdict(list)
        for tid, bs in F["bids"].items():
            per_buyer[(F["tenders"].get(tid) or {}).get("buyer")].append((tid, bs))
        # baseline: each firm's win rate in tenders anywhere
        wins, bids_n = defaultdict(int), defaultdict(int)
        for bs in F["bids"].values():
            for b in bs:
                bids_n[b["bidder"]] += 1
                wins[b["bidder"]] += bool(b["won"])
        for buyer, items in per_buyer.items():
            w = defaultdict(int)
            for _, bs in items:
                for a, b in combinations(sorted({x["bidder"] for x in bs if x["bidder"] is not None}), 2):
                    w[(a, b)] += 1
            edges = [(a, b, n) for (a, b), n in w.items() if n >= 3]
            if len(edges) < 2:
                continue
            nodes = sorted({x for a, b, _ in edges for x in (a, b)})
            idx = {n: i for i, n in enumerate(nodes)}
            g = ig.Graph(n=len(nodes), edges=[(idx[a], idx[b]) for a, b, _ in edges])
            g.es["weight"] = [n for *_, n in edges]
            for comm in g.community_leiden(objective_function="modularity", weights="weight"):
                club = {nodes[i] for i in comm}
                if len(club) < 3:
                    continue
                joint = [(tid, bs) for tid, bs in items if len({b["bidder"] for b in bs} & club) >= 2]
                won = sum(any(b["won"] and b["bidder"] in club for b in bs) for _, bs in joint)
                rate = won / len(joint) if joint else 0
                solo = [(wins[m] - sum(any(b["won"] and b["bidder"] == m for b in bs) for _, bs in joint),
                         bids_n[m] - sum(any(b["bidder"] == m for b in bs) for _, bs in joint)) for m in club]
                base = sum(x for x, _ in solo) / max(1, sum(n for _, n in solo))
                if len(joint) >= 5 and rate >= 0.8 and rate >= base + 0.4:
                    yield {"fingerprint": fingerprint(buyer, sorted(club)), "entity_ids": sorted(club) + [buyer], "strength": 0.6,
                           "refs": {"tenders": [t for t, _ in joint]},
                           "metrics": {"club_size": len(club), "joint_tenders": len(joint), "club_win_rate": round(rate, 2),
                                       "members_win_rate_elsewhere": round(base, 2)},
                           "summary": f"{len(club)} firms bid together in {len(joint)} tenders at this buyer and won {won}; "
                                      f"on their own they win {base:.0%} of the time"}
