"""M9 Social Watch flags: SM01 promotes a linked company, SM03 ad payer later wins contracts, SM12 follower jumps."""
import statistics
from collections import defaultdict
from datetime import timedelta

from core.models import AdRecord, Entity, SocialAccount, SocialPost
from core.normalize import name_native
from detectors._frame import frame
from detectors._people import linked_companies, positions
from detectors.base import Detector, fingerprint, register


def _mentions(text, names):
    t = " " + name_native(text or "") + " "
    return [cid for cid, n in names.items() if len(n) >= 6 and f" {n} " in t]


@register
class SM01PromotesLinkedCompany(Detector):
    id, family, version = "SM01", "SM", "1.0"
    record_types = {"social_post"}
    description = "Official's post names a company linked to them or paid by their body"
    innocent_reasons = ["Announcing a public project that the company delivers", "Thanking a local employer"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cl = F["cluster"]
        pos = positions(session, cl)
        paid = defaultdict(set)
        for c in F["contracts"]:
            if c["buyer"] is not None and c["supplier"] is not None:
                paid[c["buyer"]].add(c["supplier"])
        for acct in session.query(SocialAccount).filter_by(status="confirmed"):
            person = cl.get(acct.person_id)
            linked = {c for c, _, _ in linked_companies(session, cl, person)}
            bodies = {cl.get(p.body_id) for p in pos.get(person, [])}
            payees = set().union(*[paid[b] for b in bodies]) if bodies else set()
            want = linked | payees
            if not want:
                continue
            names = {}
            for e in session.query(Entity).filter(Entity.cluster_id.in_(want)):
                names.setdefault(e.cluster_id, name_native(e.canonical_name))
            for p in session.query(SocialPost).filter_by(account_id=acct.id):
                for cid in _mentions(p.text, names):
                    s = 0.8 if cid in linked else 0.5
                    yield {"fingerprint": fingerprint(p.id, cid), "entity_ids": [person, cid], "refs": {"post": p.id},
                           "strength": s, "event_date": p.at.date() if p.at else None,
                           "metrics": {"platform": acct.platform, "link": "linked company" if cid in linked else "paid by their body", "url": p.url},
                           "summary": f"Post on {acct.platform} names a company {'linked to them' if cid in linked else 'their body pays'}"}


@register
class SM03AdPayerWins(Detector):
    id, family, version = "SM03", "SM", "1.0"
    record_types = {"ad_record", "contract"}
    description = "Organisation that paid for a politician's ads later wins contracts from their body"
    innocent_reasons = ["Party or campaign vehicles sometimes share names with companies"]

    def run(self, session, ctx):
        F = frame(session, ctx)
        cl = F["cluster"]
        pos = positions(session, cl)
        wins = defaultdict(list)
        for c in F["contracts"]:
            if c["supplier"] is not None and c["award"]:
                wins[(c["supplier"], c["buyer"])].append(c)
        for ad in session.query(AdRecord).filter(AdRecord.payer_id.isnot(None), AdRecord.person_id.isnot(None)):
            payer, person = cl.get(ad.payer_id), cl.get(ad.person_id)
            for p in pos.get(person, []):
                hits = [c for c in wins.get((payer, cl.get(p.body_id)), []) if ad.start and timedelta(0) <= c["award"] - ad.start <= timedelta(days=1460)]
                if hits:
                    yield {"fingerprint": fingerprint(ad.id, p.body_id), "entity_ids": [person, payer, cl.get(p.body_id)],
                           "refs": {"ad": ad.id, "contracts": [c["id"] for c in hits]}, "strength": 0.8,
                           "value_eur": sum(c["value"] or 0 for c in hits), "event_date": max(c["award"] for c in hits),
                           "metrics": {"ad_start": str(ad.start), "spend": [ad.spend_min, ad.spend_max], "contracts": len(hits)},
                           "summary": f"The payer of ads for the {p.role} later won {len(hits)} contract(s) from that body"}


@register
class SM12FollowerJump(Detector):
    id, family, version = "SM12", "SM", "1.0"
    record_types = {"social_account"}
    description = "Sudden follower jump (possibly bought followers)"
    innocent_reasons = ["Viral post or TV appearance", "Platform verification or recommendation"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        for a in session.query(SocialAccount).filter_by(status="confirmed"):
            ser = [(d, n) for d, n in (a.followers or []) if n]
            if len(ser) < 8:
                continue
            deltas = [b[1] - a_[1] for a_, b in zip(ser, ser[1:])]
            for i in range(5, len(deltas)):
                base = deltas[:i]
                med = statistics.median(base)
                mad = statistics.median([abs(x - med) for x in base]) or 1
                z = (deltas[i] - med) / (1.4826 * mad)
                if z > 8 and deltas[i] > 0.05 * ser[i][1]:
                    yield {"fingerprint": fingerprint(a.id, ser[i + 1][0]), "entity_ids": [cl.get(a.person_id)], "strength": 0.4,
                           "metrics": {"platform": a.platform, "date": ser[i + 1][0], "gain": deltas[i], "robust_z": round(z, 1)},
                           "summary": f"{a.platform} followers jumped by {deltas[i]:,} in one step (usual change {med:,.0f})"}
