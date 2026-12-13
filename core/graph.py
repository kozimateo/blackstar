"""Relation graph over entity clusters: paths with provenance, communities, ownership cycles, centrality."""
from collections import defaultdict

import igraph as ig
import networkx as nx

from core.models import Entity, Relation


class Graph:
    def __init__(self, session, types=None):
        cluster = dict(session.query(Entity.id, Entity.cluster_id).all())
        q = session.query(Relation)
        if types:
            q = q.filter(Relation.type.in_(types))
        self.edges = []  # (src_cluster, dst_cluster, relation)
        for r in q:
            s, d = cluster.get(r.src_id), cluster.get(r.dst_id)
            if s is not None and d is not None and s != d:
                self.edges.append((s, d, r))
        nodes = sorted({x for s, d, _ in self.edges for x in (s, d)})
        self.idx = {c: i for i, c in enumerate(nodes)}
        self.nodes = nodes
        self.g = ig.Graph(n=len(nodes), edges=[(self.idx[s], self.idx[d]) for s, d, _ in self.edges], directed=False)
        self.g.es["rel_id"] = [r.id for _, _, r in self.edges]
        self.g.es["type"] = [r.type for _, _, r in self.edges]
        self.g.es["doc"] = [r.source_doc_id for _, _, r in self.edges]

    def paths(self, src_cluster, dst_cluster, max_hops=2):
        """All simple paths of <= max_hops edges; each path is a list of edges with relation id, type and source doc."""
        if src_cluster not in self.idx or dst_cluster not in self.idx:
            return []
        out = []
        for vp in self.g.get_all_simple_paths(self.idx[src_cluster], to=self.idx[dst_cluster], maxlen=max_hops, max_results=500):
            steps = []
            for u, v in zip(vp, vp[1:]):
                eid = self.g.get_eid(u, v)
                e = self.g.es[eid]
                steps.append({"from": self.nodes[u], "to": self.nodes[v], "relation_id": e["rel_id"],
                              "type": e["type"], "source_doc_id": e["doc"]})
            out.append(steps)
        return sorted(out, key=len)

    def communities(self):
        if self.g.vcount() == 0:
            return {}
        part = self.g.community_leiden(objective_function="modularity", n_iterations=-1)
        return {self.nodes[v]: m for v, m in enumerate(part.membership)}

    def centrality(self):
        if self.g.vcount() == 0:
            return {}
        pr = self.g.pagerank()
        return {self.nodes[v]: pr[v] for v in range(self.g.vcount())}


def ownership_cycles(session, max_len=6):
    """Cycles in owner_of relations (N03), as lists of entity clusters."""
    cluster = dict(session.query(Entity.id, Entity.cluster_id).all())
    G = nx.DiGraph()
    for r in session.query(Relation).filter(Relation.type == "owner_of"):
        s, d = cluster.get(r.src_id), cluster.get(r.dst_id)
        if s is not None and d is not None and s != d:
            G.add_edge(s, d, rel=r.id)
    seen, out = set(), []
    for cyc in nx.simple_cycles(G, length_bound=max_len):
        key = frozenset(cyc)
        if key not in seen:
            seen.add(key)
            out.append(cyc)
    return out


def neighbours(session, cluster_id, types=None):
    cl = dict(session.query(Entity.id, Entity.cluster_id).all())
    members = [e for e, c in cl.items() if c == cluster_id]
    q = session.query(Relation).filter((Relation.src_id.in_(members)) | (Relation.dst_id.in_(members)))
    if types:
        q = q.filter(Relation.type.in_(types))
    out = defaultdict(list)
    for r in q:
        other = cl.get(r.dst_id) if cl.get(r.src_id) == cluster_id else cl.get(r.src_id)
        out[other].append(r)
    return out
