"""C03: FakeCompetitors (spec §5, C: Companies)."""
from collections import defaultdict

from core import normalize as N
from core.models import Bid, Entity, Tender
from detectors._company import cluster_attrs, d, people_of
from detectors.base import Detector, fingerprint, register


@register
class C03FakeCompetitors(Detector):
    id, family, version = "C03", "C", "1.0"
    record_types = {"bid", "entity", "relation"}
    description = "Bidders in the same tender share a director, owner, address, phone or email domain"
    innocent_reasons = ["Companies in the same group may legally bid separately if disclosed",
                        "Shared serviced office or accountant address"]

    def run(self, session, ctx):
        bids = defaultdict(list)
        for b, e in session.query(Bid, Entity).join(Entity, Entity.id == Bid.bidder_id):
            bids[b.tender_id].append(e)
        people_cache, attrs_cache = {}, {}
        for tid, bidders in bids.items():
            clusters = {}
            for e in bidders:
                clusters.setdefault(e.cluster_id, e)
            cl = sorted(clusters)
            if len(cl) < 2:
                continue
            for i in range(len(cl)):
                for j in range(i + 1, len(cl)):
                    a, b = cl[i], cl[j]
                    for x in (a, b):
                        if x not in people_cache:
                            people_cache[x] = {(r.type, e.cluster_id) for r, e in people_of(session, x)}
                            attrs_cache[x] = cluster_attrs(session, x)
                    shared = []
                    pa, pb = {p for _, p in people_cache[a]}, {p for _, p in people_cache[b]}
                    if pa & pb:
                        shared.append("director/owner")
                    aa, ab = attrs_cache[a], attrs_cache[b]
                    if aa.get("address") and N.address_norm(aa["address"]) == N.address_norm(ab.get("address") or ""):
                        shared.append("address")
                    if aa.get("phone") and aa.get("phone") == ab.get("phone"):
                        shared.append("phone")
                    if aa.get("email_domain") and aa.get("email_domain") == ab.get("email_domain"):
                        shared.append("email domain")
                    if not shared:
                        continue
                    t = session.get(Tender, tid)
                    strength = min(1.0, 0.8 + 0.05 * (len(shared) - 1))
                    yield {"fingerprint": fingerprint(tid, a, b), "entity_ids": [a, b], "refs": {"tender": tid},
                           "strength": strength, "metrics": {"shared": shared, "shared_people": sorted(pa & pb)},
                           "value_eur": t.value_eur if t else None, "event_date": d(t.publish_date) if t else None,
                           "summary": f"Competing bidders {clusters[a].canonical_name} and {clusters[b].canonical_name} "
                                      f"share {', '.join(shared)}"}
