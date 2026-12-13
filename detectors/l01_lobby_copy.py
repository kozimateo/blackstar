"""L01 (M1): an amendment or bill copies text from a lobby submission dated before it.
L02: the MEP/official who tabled it met that lobby within 90 days (links to P06)."""
from collections import Counter

from core.models import Entity, LobbyMeeting, TextDoc
from detectors._frame import frame
from detectors.base import Detector, fingerprint, register
from engines import lobbyprint as lp


def _pairs(session, ctx):
    if "lobbyprint" in ctx:
        return ctx["lobbyprint"]
    lob = {d.id: d for d in session.query(TextDoc).filter(TextDoc.kind == "lobby")}
    ams = {d.id: d for d in session.query(TextDoc).filter(TextDoc.kind.in_(("amendment", "bill")))}
    lw = {i: lp.words(d.text) for i, d in lob.items()}
    aw = {i: lp.words(d.text) for i, d in ams.items()}
    bp = lp.Boilerplate(list(lw.values()) + list(aw.values()), min_docs=max(8, len(lw) // 20))
    for o in session.query(TextDoc).filter(TextDoc.kind == "original"):  # the proposal text itself is never "copied"
        ow = lp.words(o.text)
        bp.grams |= {" ".join(ow[i:i + 8]) for i in range(max(0, len(ow) - 7))}
    df = Counter()
    for ws in list(lw.values()) + list(aw.values()):
        df.update({" ".join(ws[i:i + 3]) for i in range(max(0, len(ws) - 2))})
    out = []
    for (a_id, l_id), pos in lp.containment_candidates(aw, lw, bp).items():
        a, lobby = ams[a_id], lob[l_id]
        if not (a.date and lobby.date and lobby.date < a.date):
            continue
        al = lp.align(aw[a_id], lp.window(lw[l_id], pos, len(aw[a_id])), bp)
        if lp.is_match(al):
            copied = [w for r in al["runs"] for w in aw[a_id][r["a"]:r["a"] + r["size"]]]
            out.append((a, lobby, al, lp.rarity(copied, df, len(lw) + len(aw))))
    ctx["lobbyprint"] = out
    return out


@register
class L01LobbyCopy(Detector):
    id, family, version = "L01", "L", "1.0"
    record_types = {"text_doc"}
    description = "Law or amendment text matches an earlier lobby submission word for word"
    innocent_reasons = ["The lobby may have quoted an earlier public draft", "Both may copy the same standard or earlier law",
                        "Using good stakeholder wording openly is legal; what matters is disclosure"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        for a, lobby, al, rare in _pairs(session, ctx):
            s = min(0.9, 0.4 + 0.25 * min(1.0, al["covered"] / 80) + 0.15 * al["share"] + 0.1 * rare)
            authors = [cl.get(x) for x in (a.author_ids or []) if cl.get(x)]
            yield {"fingerprint": fingerprint(a.id, lobby.id), "entity_ids": [cl.get(lobby.org_id)] + authors,
                   "refs": {"amendment": a.id, "submission": lobby.id}, "strength": round(s, 2), "event_date": a.date,
                   "metrics": {"longest_run_words": al["longest"], "share_of_amendment": al["share"], "rarity": round(rare, 2),
                               "submitted": str(lobby.date), "tabled": str(a.date), "ref": a.ref},
                   "evidence_doc_ids": [x for x in (a.source_doc_id, lobby.source_doc_id) if x],
                   "summary": f"{int(al['share'] * 100)}% of {a.title or 'an amendment'} ({al['longest']} words in a row) matches a "
                              f"submission filed {(a.date - lobby.date).days} days earlier"}


@register
class L02TablerMetLobby(Detector):
    id, family, version = "L02", "L", "1.0"
    record_types = {"text_doc", "lobby_meeting"}
    description = "Whoever tabled the copied text met that lobby within 90 days"
    innocent_reasons = ["Meetings with stakeholders are normal and often declared"]

    def run(self, session, ctx):
        cl = frame(session, ctx)["cluster"]
        meets = {}
        for m in session.query(LobbyMeeting).filter(LobbyMeeting.person_id.isnot(None), LobbyMeeting.org_id.isnot(None)):
            meets.setdefault((cl.get(m.person_id), cl.get(m.org_id)), []).append(m)
        for a, lobby, al, _ in _pairs(session, ctx):
            for author in a.author_ids or []:
                hits = [m for m in meets.get((cl.get(author), cl.get(lobby.org_id)), [])
                        if m.date and a.date and abs((a.date - m.date).days) <= 90]
                if hits:
                    who = session.get(Entity, author)
                    yield {"fingerprint": fingerprint(a.id, lobby.id, author), "entity_ids": [cl.get(author), cl.get(lobby.org_id)],
                           "refs": {"amendment": a.id, "submission": lobby.id, "meetings": [m.id for m in hits]}, "strength": 0.6,
                           "event_date": a.date, "metrics": {"meetings": len(hits), "closest_days": min(abs((a.date - m.date).days) for m in hits)},
                           "evidence_doc_ids": [m.source_doc_id for m in hits if m.source_doc_id],
                           "summary": f"{who.canonical_name if who else 'The tabler'} met the submitting organisation "
                                      f"{min(abs((a.date - m.date).days) for m in hits)} days from tabling text that matches its submission"}
