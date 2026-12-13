"""O5 Crypto Trail: follow public blockchain money from and to known addresses.

Known addresses come only from public sources: the US sanctions list (OFAC SDN "Digital Currency Address" entries,
including sanctioned mixers), reported scam addresses loaded from a list, and addresses published by organisations,
parties or officials themselves (donation pages, declarations, token contracts) entered by a reviewer with the source
link. We never guess who owns an anonymous wallet: other addresses are shown as addresses.
Tracing uses public explorers without keys: Blockstream Esplora (Bitcoin) and Blockscout (Ethereum); Etherscan is used
when ETHERSCAN_API_KEY is set. Exposure = a path of up to 2 hops between the address and a sanctioned, mixer or scam
address, with the transactions on it. Flag CR04 (dirty money in) on watched addresses."""
import logging
import re
import time
import xml.etree.ElementTree as ET
from collections import deque
from datetime import datetime

from core import config

log = logging.getLogger("engines.crypto")
SDN = "https://www.treasury.gov/ofac/downloads/sdn.xml"
ESPLORA = "https://blockstream.info/api"
BLOCKSCOUT = "https://eth.blockscout.com/api/v2"
CHAINS = {"XBT": "btc", "ETH": "eth", "USDT": "eth", "USDC": "eth", "LTC": "ltc", "TRX": "trx", "XMR": "xmr", "BSC": "bsc", "ARB": "arb"}
BTC_RE = re.compile(r"^(bc1[0-9a-z]{25,62}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$")
ETH_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


def chain_of(addr):
    a = (addr or "").strip()
    return "eth" if ETH_RE.match(a) else "btc" if BTC_RE.match(a) else None


def norm(addr):
    a = (addr or "").strip()
    return a.lower() if ETH_RE.match(a) else a


def sync_ofac(session, transport=None):
    """Sanctioned addresses from the OFAC SDN list (public domain)."""
    from core.archive import archive_bytes
    from core.models import CryptoAddress
    from ingest.http import client
    with client(transport, timeout=180) as c:
        r = c.get(SDN, follow_redirects=True)
        r.raise_for_status()
    doc = archive_bytes(session, r.content, url=SDN, source="ofac-sdn", content_type="text/xml")
    root = ET.fromstring(r.content)
    ns = {"n": root.tag.split("}")[0].strip("{")} if root.tag.startswith("{") else {}
    p = "n:" if ns else ""
    have = {a for (a,) in session.query(CryptoAddress.address).filter(CryptoAddress.category == "sanctioned")}
    n = 0
    for e in root.iter(("{%s}sdnEntry" % ns["n"]) if ns else "sdnEntry"):
        name = " ".join(x for x in [(e.findtext(f"{p}firstName", namespaces=ns) or ""), (e.findtext(f"{p}lastName", namespaces=ns) or "")] if x).strip()
        uid = e.findtext(f"{p}uid", namespaces=ns)
        progs = [x.text for x in e.iter(("{%s}program" % ns["n"]) if ns else "program")]
        for i in e.iter(("{%s}id" % ns["n"]) if ns else "id"):
            t = i.findtext(f"{p}idType", namespaces=ns) or ""
            if not t.startswith("Digital Currency Address"):
                continue
            cur = t.rsplit("-", 1)[-1].strip()
            addr = norm(i.findtext(f"{p}idNumber", namespaces=ns) or "")
            if not addr or addr in have:
                continue
            have.add(addr)
            mixer = bool(re.search(r"tornado|sinbad|blender|mixer", name, re.I))
            ch = chain_of(addr) or ("trx" if re.match(r"^T[1-9A-HJ-NP-Za-km-z]{33}$", addr) else CHAINS.get(cur, cur.lower()))
            session.add(CryptoAddress(address=addr, chain=ch, category="mixer" if mixer else "sanctioned",
                                      label=name[:300], source=f"OFAC SDN uid {uid} ({', '.join(progs)[:80]})", source_url=SDN,
                                      source_doc_id=doc.id, added=datetime.utcnow()))
            n += 1
    session.flush()
    return n


def add_watched(session, address, label, source_url, entity_id=None, category="watched"):
    """An address published by an organisation, party or official (their own page, declaration or token contract)."""
    from core.models import CryptoAddress
    if not source_url or not source_url.startswith("https://"):
        raise ValueError("a public source link is required")
    ch = chain_of(address)
    if not ch:
        raise ValueError("not a Bitcoin or Ethereum address")
    a = norm(address)
    row = session.query(CryptoAddress).filter_by(address=a).first() or CryptoAddress(address=a, chain=ch, added=datetime.utcnow())
    row.category, row.label, row.source_url, row.entity_id, row.source = category, label[:300], source_url, entity_id, "published by the owner"
    session.add(row)
    session.flush()
    return row


def load_scam_list(session, rows, source_url):
    """Reported scam addresses (address, label) from a public list."""
    from core.models import CryptoAddress
    have = {a for (a,) in session.query(CryptoAddress.address)}
    n = 0
    for r in rows:
        a = norm(r.get("address"))
        if a and chain_of(a) and a not in have:
            session.add(CryptoAddress(address=a, chain=chain_of(a), category="scam", label=(r.get("label") or "reported scam")[:300],
                                      source="reported scam list", source_url=source_url, added=datetime.utcnow()))
            have.add(a)
            n += 1
    session.flush()
    return n


# ---------------------------------------------------------------- explorers
def counterparties(address, transport=None, limit=50):
    """[(other_address, direction 'in'|'out', value, txid, time)] from the address's recent transactions."""
    from ingest.http import client
    ch = chain_of(address)
    out = []
    with client(transport, timeout=40) as c:
        if ch == "btc":
            r = c.get(f"{ESPLORA}/address/{address}/txs")
            if r.status_code != 200:
                return out
            for tx in r.json()[:limit]:
                t = (tx.get("status") or {}).get("block_time")
                ins = {v.get("prevout", {}).get("scriptpubkey_address") for v in tx.get("vin", [])}
                outs = [(v.get("scriptpubkey_address"), v.get("value", 0)) for v in tx.get("vout", [])]
                if address in ins:
                    out += [(a, "out", val / 1e8, tx["txid"], t) for a, val in outs if a and a != address]
                else:
                    recv = sum(val for a, val in outs if a == address) / 1e8
                    out += [(a, "in", recv, tx["txid"], t) for a in ins if a and a != address]
        elif ch == "eth":
            key = config.get("ETHERSCAN_API_KEY")
            if key:
                r = c.get("https://api.etherscan.io/v2/api", params={"chainid": 1, "module": "account", "action": "txlist", "address": address,
                                                                     "sort": "desc", "page": 1, "offset": limit, "apikey": key})
                rows = r.json().get("result") or [] if r.status_code == 200 else []
                for tx in rows if isinstance(rows, list) else []:
                    frm, to = (tx.get("from") or "").lower(), (tx.get("to") or "").lower()
                    val = int(tx.get("value") or 0) / 1e18
                    out.append((to, "out", val, tx["hash"], int(tx.get("timeStamp") or 0)) if frm == address else (frm, "in", val, tx["hash"], int(tx.get("timeStamp") or 0)))
            else:
                r = c.get(f"{BLOCKSCOUT}/addresses/{address}/transactions")
                items = r.json().get("items", []) if r.status_code == 200 else []
                for tx in items[:limit]:
                    frm = ((tx.get("from") or {}).get("hash") or "").lower()
                    to = ((tx.get("to") or {}).get("hash") or "").lower()
                    val = int(tx.get("value") or 0) / 1e18
                    ts = tx.get("timestamp")
                    out.append((to, "out", val, tx["hash"], ts) if frm == address else (frm, "in", val, tx["hash"], ts))
    return [x for x in out if x[0]]


def exposure(session, address, hops=2, transport=None, fanout=12, pause=0.3):
    """Paths (≤ hops) from the address to known sanctioned / mixer / scam addresses, both directions."""
    from core.models import CryptoAddress
    a0 = norm(address)
    known = {r.address: r for r in session.query(CryptoAddress).filter(CryptoAddress.category.in_(("sanctioned", "mixer", "scam")))}
    me = session.query(CryptoAddress).filter_by(address=a0).first()
    res = {"address": a0, "chain": chain_of(a0), "listed": None, "paths": [], "checked": 0}
    if a0 in known:
        k = known[a0]
        res["listed"] = {"category": k.category, "label": k.label, "source": k.source}
    if me and me.category == "watched":
        res["watched"] = {"label": me.label, "source_url": me.source_url}
    q, seen = deque([(a0, [])]), {a0}
    while q:
        addr, path = q.popleft()
        if len(path) >= hops:
            continue
        try:
            cps = counterparties(addr, transport)
        except Exception as e:  # noqa: BLE001
            log.info("explorer failed for %s: %s", addr, e)
            cps = []
        res["checked"] += 1
        time.sleep(pause)
        agg = {}
        for other, d, val, txid, t in cps:
            o = norm(other)
            a = agg.setdefault((o, d), [0.0, txid, t])
            a[0] += val or 0
        for (o, d), (val, txid, t) in sorted(agg.items(), key=lambda kv: -kv[1][0])[:fanout]:
            if o == a0 or any(o in (st["from"], st["to"]) for st in path):
                continue   # back to where we started: not a new path
            step = path + [{"from": o if d == "in" else addr, "to": addr if d == "in" else o, "value": round(val, 8), "tx": txid, "time": t, "direction": d}]
            if o in known:
                k = known[o]
                res["paths"].append({"hops": len(step), "end": o, "category": k.category, "label": k.label, "source": k.source, "steps": step})
            if o not in seen and len(step) < hops:
                seen.add(o)
                q.append((o, step))
    res["paths"].sort(key=lambda p: p["hops"])
    return res


def check_watched(session, transport=None):
    """Run exposure for every watched (published) address and store the result for CR04."""
    from core.models import CryptoAddress
    n = 0
    for w in session.query(CryptoAddress).filter_by(category="watched"):
        w.exposure = exposure(session, w.address, transport=transport)
        w.checked_at = datetime.utcnow()
        n += 1
    session.flush()
    return n
