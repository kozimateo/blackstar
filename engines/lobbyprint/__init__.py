"""M1 Lobby Fingerprint: find amendment or bill text that copies an earlier lobby submission.

1. Word 8-gram fingerprints (1 in 4 kept by hash, MOSS-style winnowing) in an inverted index over the submissions:
   containment, not whole-document similarity, so a 30-word passage inside a 40-page position paper is still found.
   (MinHash/LSH stays available for near-duplicate documents.)
2. Exact word alignment (longest common runs, difflib) on each candidate pair.
3. A match counts when >= 25 consecutive words, or >= 60% of the amendment, align with a submission dated BEFORE it.
Boilerplate (standard legal phrasing, and any 8-gram seen in many unrelated documents) is removed before scoring."""
import hashlib
import re
import struct
from collections import Counter, defaultdict
from difflib import SequenceMatcher

WORD = re.compile(r"\w+", re.U)
NUM_PERM = 64
BANDS, ROWS = 16, 4
MIN_RUN = 25
MIN_SHARE = 0.60
_P = (1 << 61) - 1
_A = [(i * 0x9E3779B97F4A7C15 + 0x632BE59BD9B4E019) % _P or 1 for i in range(1, NUM_PERM + 1)]
_B = [(i * 0xC2B2AE3D27D4EB4F + 0x165667B19E3779F9) % _P for i in range(1, NUM_PERM + 1)]

BOILERPLATE = [
    "having regard to the treaty on the functioning of the european union",
    "acting in accordance with the ordinary legislative procedure",
    "after transmission of the draft legislative act to the national parliaments",
    "this regulation shall be binding in its entirety and directly applicable in all member states",
    "this regulation shall enter into force on the twentieth day following that of its publication in the official journal of the european union",
    "member states shall bring into force the laws regulations and administrative provisions necessary to comply with this directive",
    "the commission shall be empowered to adopt delegated acts in accordance with article",
    "without prejudice to", "in accordance with article", "for the purposes of this regulation",
    "having regard to the opinion of the european economic and social committee",
    "having regard to the opinion of the committee of the regions",
    "text proposed by the commission", "amendment", "justification",
]


def words(text):
    return [w.lower() for w in WORD.findall(text or "")]


def _shingles(ws, k=5):
    return {" ".join(ws[i:i + k]) for i in range(max(0, len(ws) - k + 1))}


def _h(s):
    return struct.unpack("<Q", hashlib.blake2b(s.encode(), digest_size=8).digest())[0]


def minhash(ws):
    hs = [_h(s) for s in _shingles(ws)]
    if not hs:
        return None
    return [min((a * x + b) % _P for x in hs) for a, b in zip(_A, _B)]


class Boilerplate:
    """Phrase list plus corpus-frequent 8-grams (seen in >= min_docs documents from >= min_orgs different authors)."""

    def __init__(self, docs=(), min_docs=8):
        self.grams = set()
        for p in BOILERPLATE:
            ws = p.split()
            if len(ws) >= 8:
                self.grams |= {" ".join(ws[i:i + 8]) for i in range(len(ws) - 7)}
        df = Counter()
        for ws in docs:
            df.update({" ".join(ws[i:i + 8]) for i in range(max(0, len(ws) - 7))})
        self.grams |= {g for g, n in df.items() if n >= min_docs}
        self.short = {p for p in BOILERPLATE if len(p.split()) < 8}

    def mask(self, ws):
        """True where the word is part of boilerplate."""
        m = [False] * len(ws)
        for i in range(max(0, len(ws) - 7)):
            if " ".join(ws[i:i + 8]) in self.grams:
                for j in range(i, i + 8):
                    m[j] = True
        return m


def align(a_ws, b_ws, bp=None, min_block=6):
    """Aligned runs between amendment words a and submission words b, boilerplate words not counted."""
    sm = SequenceMatcher(None, a_ws, b_ws, autojunk=False)
    am = bp.mask(a_ws) if bp else [False] * len(a_ws)
    runs = []
    for blk in sm.get_matching_blocks():
        if blk.size < min_block:
            continue
        real = sum(1 for k in range(blk.a, blk.a + blk.size) if not am[k])
        if real >= min_block:
            runs.append({"a": blk.a, "b": blk.b, "size": blk.size, "real": real})
    covered = sum(r["real"] for r in runs)
    longest = max((r["real"] for r in runs), default=0)
    content = max(1, sum(1 for x in am if not x))
    return {"runs": runs, "longest": longest, "share": round(covered / content, 3), "covered": covered}


MIN_COVERED_FOR_SHARE = 20  # a 60% share of a 12-word definition is a standard phrase, not a copied amendment


def is_match(al):
    return al["longest"] >= MIN_RUN or (al["share"] >= MIN_SHARE and al["covered"] >= MIN_COVERED_FOR_SHARE)


GRAM, KEEP = 8, 4


def fingerprints(ws, bp_grams=frozenset()):
    """{hash: [positions]} for kept 8-grams that are not boilerplate."""
    out = {}
    for i in range(max(0, len(ws) - GRAM + 1)):
        g = " ".join(ws[i:i + GRAM])
        if g in bp_grams:
            continue
        h = _h(g)
        if h % KEEP == 0:
            out.setdefault(h, []).append(i)
    return out


def containment_candidates(amends, lobbies, bp=None, min_hits=1):
    """amends/lobbies: {id: words}. Returns {(amend_id, lobby_id): [lobby positions of shared fingerprints]}."""
    grams = bp.grams if bp else frozenset()
    index = {}
    for lid, ws in lobbies.items():
        for h, pos in fingerprints(ws, grams).items():
            index.setdefault(h, []).append((lid, pos[0]))
    out = {}
    for aid, ws in amends.items():
        for h in fingerprints(ws, grams):
            for lid, p in index.get(h, ()):
                out.setdefault((aid, lid), []).append(p)
    return {k: v for k, v in out.items() if len(v) >= min_hits}


def window(lobby_ws, positions, span):
    """The lobby passage around the densest cluster of shared fingerprints."""
    positions = sorted(positions)
    best, bi = 0, 0
    j = 0
    for i, p in enumerate(positions):
        while positions[j] < p - span:
            j += 1
        if i - j + 1 > best:
            best, bi = i - j + 1, i
    centre = positions[bi]
    lo = max(0, centre - span - 50)
    return lobby_ws[lo: centre + span + 50]


def candidates(left, right):
    """left/right: {id: words}. LSH over MinHash bands -> set of (left_id, right_id) pairs."""
    buckets = defaultdict(lambda: (set(), set()))
    for side, docs in ((0, left), (1, right)):
        for i, ws in docs.items():
            sig = minhash(ws)
            if sig is None:
                continue
            for b in range(BANDS):
                buckets[(b, tuple(sig[b * ROWS:(b + 1) * ROWS]))][side].add(i)
    pairs = set()
    for ls, rs in buckets.values():
        for x in ls:
            for y in rs:
                pairs.add((x, y))
    return pairs


def highlight(a_ws, runs):
    """Amendment text with copied words wrapped in [[ ]] for the side-by-side view."""
    mark = [False] * len(a_ws)
    for r in runs:
        for k in range(r["a"], r["a"] + r["size"]):
            mark[k] = True
    out, inside = [], False
    for w, m in zip(a_ws, mark):
        if m and not inside:
            out.append("[[")
            inside = True
        if not m and inside:
            out.append("]]")
            inside = False
        out.append(w)
    if inside:
        out.append("]]")
    return " ".join(out).replace("[[ ", "[[").replace(" ]]", "]]")


def rarity(ws, df, n_docs):
    """Mean inverse document frequency of the copied words' 3-grams: rare wording = stronger evidence."""
    import math
    grams = [" ".join(ws[i:i + 3]) for i in range(max(0, len(ws) - 2))]
    if not grams:
        return 0.0
    return sum(math.log((1 + n_docs) / (1 + df.get(g, 0))) for g in grams) / len(grams) / math.log(1 + n_docs)
