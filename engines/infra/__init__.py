"""O1 Infra X-ray: which websites are run by the same operator.

For each domain we crawl (investigation seeds — flagged companies' sites, scam lists, media outlets — never the links
people check in Link Check) we keep dated snapshots: DNS (A/AAAA, NS, MX via DNS-over-HTTPS), the domain's certificate
names (crt.sh certificate logs), registration data (RDAP), and the tracking and ad IDs on its home page (Google
Analytics / Tag Manager / Ads, AdSense publisher, Meta pixel, Yandex Metrica, Hotjar, Microsoft Clarity, TikTok pixel,
Matomo). The page is fetched as text through the SSRF-safe fetcher; scripts are never run.
Sites are linked when they share a tracking/ad ID or a certificate (strong), a private name server or a dedicated IP
(medium; big shared hosts and CDNs are ignored), or a registrant pattern (weak). Connected sites form a cluster; every
link carries the evidence ("explain this link")."""
import hashlib
import logging
import re
from collections import defaultdict
from datetime import datetime

from core import config, netsafe

log = logging.getLogger("engines.infra")
TRACKERS = [
    ("ga", re.compile(r"\b(UA-\d{4,10})-\d{1,4}\b")),
    ("ga4", re.compile(r"\b(G-[A-Z0-9]{8,12})\b")),
    ("gtm", re.compile(r"\b(GTM-[A-Z0-9]{5,9})\b")),
    ("gads", re.compile(r"\b(AW-\d{8,12})\b")),
    ("adsense", re.compile(r"\b(ca-pub-\d{10,20}|pub-\d{14,20})\b")),
    ("fbpixel", re.compile(r"fbq\(\s*['\"]init['\"]\s*,\s*['\"](\d{12,20})['\"]")),
    ("yandex", re.compile(r"(?:ym\(|mc\.yandex\.ru/watch/)\s*(\d{6,10})")),
    ("hotjar", re.compile(r"hjid\s*[:=]\s*(\d{5,9})")),
    ("clarity", re.compile(r"clarity\.ms/tag/([a-z0-9]{8,12})")),
    ("tiktok", re.compile(r"ttq\.load\(\s*['\"]([A-Z0-9]{15,25})['\"]")),
    ("matomo", re.compile(r"setSiteId['\"]?\s*,\s*['\"]?(\d{1,5})['\"]?\s*\]\).*?(?:u\s*=\s*['\"]([^'\"]+)['\"])", re.S)),
]
# signals so common they say nothing about the operator
SHARED_HOSTS = re.compile(r"cloudflare|akamai|amazonaws|awsdns|googledomains|google\.com|azure|fastly|wixdns|wix\.com|squarespace|"
                          r"shopify|domaincontrol|registrar-servers|hostgator|bluehost|ovh\.net|hetzner|digitalocean|"
                          r"vercel|netlify|github|wordpress\.com|wpengine|dnsmadeeasy|ultradns|nsone|dynect|name-services\.com|"
                          r"namecheap|gandi\.net|ionos|ui-dns|one\.com|siteground|hostinger|dns\.he\.net|afraid\.org|"
                          r"papaki|dnhost|topdns|forthnet|dns-parking|parkingcrew|sedoparking|bodis", re.I)
# front-end addresses of big platforms: thousands of unrelated sites share them
SHARED_IPS = re.compile(r"^(216\.239\.3[2468]\.21|151\.101\.|104\.(1[6-9]|2\d|3[01])\.|172\.(6[4-9]|7[01])\.|185\.199\.1(0[89]|1[01])\.|"
                        r"75\.2\.60\.5|99\.83\.190\.102|76\.76\.21\.|192\.0\.78\.|199\.36\.15[89]\.|23\.227\.38\.|2606:4700:|2a04:4e42:)")
INNOCENT = ["An ad-sales partner or network can run several publishers' ads under one ad account (AdSense 'Multiple Customer Management').",
            "A web agency can leave its own analytics or tag-manager code on client sites it built.",
            "Sister brands of one declared group share accounts openly: check the ownership records first.",
            "Hosting, nameservers and certificates are shared by unrelated customers of the same provider."]
WEIGHT = {"ga": 1.0, "ga4": 1.0, "gtm": 1.0, "gads": 1.0, "adsense": 1.0, "fbpixel": 1.0, "yandex": 1.0, "hotjar": 1.0, "clarity": 1.0,
          "tiktok": 1.0, "matomo": 0.9, "cert": 0.9, "ip": 0.5, "ns": 0.4, "registrant": 0.3}
STRONG = 0.9


def norm_domain(d):
    d = (d or "").strip().lower()
    d = re.sub(r"^https?://", "", d).split("/")[0].split(":")[0].rstrip(".")
    return d[4:] if d.startswith("www.") else d


def doh(name, rtype, transport=None):
    """DNS over HTTPS (JSON API; DOH_URL, default dns.google). Returns answers as strings."""
    from ingest.http import client
    url = config.get("DOH_URL") or "https://dns.google/resolve"
    with client(transport, timeout=15, headers={"accept": "application/dns-json"}) as c:
        r = c.get(url, params={"name": name, "type": rtype})
        if r.status_code != 200:
            return []
        j = r.json()
        return [a["data"].rstrip(".").split(" ")[-1].rstrip(".") for a in j.get("Answer", []) if a.get("type") in (1, 28, 2, 15, 5)]


def trackers(html):
    out = set()
    for kind, rx in TRACKERS:
        for m in rx.finditer(html or ""):
            v = m.group(1)
            if kind == "matomo":
                v = f"{m.group(2)}#{m.group(1)}"
            out.add(f"{kind}:{v.replace('ca-pub-', 'pub-')}")
    return sorted(out)


def cert_names(domain, transport=None):
    """Names on certificates that include this domain (crt.sh). Other names on the same certificate = same owner."""
    from ingest.http import client
    try:
        with client(transport, timeout=30) as c:
            r = c.get("https://crt.sh/", params={"q": domain, "output": "json"})
            if r.status_code != 200:
                return None
            rows = r.json()[:400]
    except Exception as e:  # noqa: BLE001
        log.info("crt.sh %s failed: %s", domain, e)
        return None
    names = set()
    for row in rows:
        for n in (row.get("name_value") or "").split("\n"):
            n = n.strip().lower().lstrip("*.")
            if n and "." in n:
                names.add(n)
    return sorted(names)[:500]


def registration(domain):
    from engines.linkcheck.checks import rdap

    class Ctx:
        transport = None
        resolver = None
    r = rdap(domain, Ctx())
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()} if r else {}


def snapshot(session, domain, transport=None, source="crawl"):
    """Fetch and store one dated snapshot of a domain's infrastructure."""
    from core.models import InfraSnapshot
    snap = InfraSnapshot(**collect(domain, transport), source=source)
    session.add(snap)
    session.flush()
    return snap


def crawl(session, domains, source="crawl", workers=8):
    """Snapshot many domains: network work in parallel threads, storing in this session. Returns (stored, failed)."""
    from concurrent.futures import ThreadPoolExecutor
    from core.models import InfraSnapshot
    ok, bad = 0, []

    def one(d):
        try:
            return d, collect(d)
        except Exception as e:  # noqa: BLE001
            return d, e
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for d, r in ex.map(one, domains):
            if isinstance(r, Exception):
                bad.append((d, type(r).__name__))
                continue
            session.add(InfraSnapshot(**r, source=source))
            ok += 1
            if ok % 20 == 0:
                session.commit()
    session.commit()
    return ok, bad


def collect(domain, transport=None):
    """Everything one snapshot needs, from the network (no database)."""
    d = norm_domain(domain)
    if not d or "." not in d:
        raise ValueError("not a domain")
    html, title, status = "", None, None
    try:
        r = netsafe.fetch(f"https://{d}/", max_bytes=2_000_000, timeout=20, transport=transport)
        status = r.status
        html = (r.body or b"").decode("utf-8", "replace")
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        title = re.sub(r"\s+", " ", m.group(1)).strip()[:300] if m else None
    except netsafe.BlockedURL:
        status = -1
    except Exception as e:  # noqa: BLE001
        log.info("fetch %s failed: %s", d, e)
    a = doh(d, "A", transport) + doh(d, "AAAA", transport)
    ns = doh(d, "NS", transport)
    mx = doh(d, "MX", transport)
    certs = cert_names(d, transport)
    reg = registration(d) if transport is None else {}
    return dict(domain=d, at=datetime.utcnow(), status=status, title=title, ips=sorted(set(a)), ns=sorted(set(ns)), mx=sorted(set(mx)),
                trackers=trackers(html), cert_names=certs, registrar=(reg.get("registrar") or None), registered=reg.get("registered"),
                page_hash=hashlib.sha256(html.encode()).hexdigest()[:32] if html else None)


def latest(session):
    from core.models import InfraSnapshot
    out = {}
    for s in session.query(InfraSnapshot).order_by(InfraSnapshot.at):
        out[s.domain] = s
    return out


def _base(d):
    parts = d.split(".")
    return ".".join(parts[-3:]) if len(parts) > 2 and parts[-2] in ("co", "com", "gov", "org", "net", "ac") else ".".join(parts[-2:])


def links(session):
    """Edges between domains with the shared signal and its evidence."""
    snaps = latest(session)
    idx = defaultdict(set)
    for d, s in snaps.items():
        for t in s.trackers or []:
            idx[("tracker", t)].add(d)
        for n in s.cert_names or []:
            if _base(n) != _base(d):
                idx[("cert", _base(n))].add(d)
        for ip in s.ips or []:
            if not SHARED_IPS.match(ip):
                idx[("ip", ip)].add(d)
        for n in s.ns or []:
            if not SHARED_HOSTS.search(n):
                idx[("ns", _base(n))].add(d)
        if s.registrar and s.registered:
            idx[("registrant", f"{s.registrar}|{s.registered[:10]}")].add(d)
    # a certificate name links the domain to that other domain if we crawl it
    for (kind, key), ds in list(idx.items()):
        if kind == "cert" and key in snaps:
            ds.add(key)
    edges = {}
    for (kind, key), ds in idx.items():
        ds = sorted(ds)
        if len(ds) < 2:
            continue
        if kind == "ip" and len(ds) > 25:      # shared hosting / CDN address: not an operator signal
            continue
        if kind == "ns" and len(ds) > 200:
            continue
        w = WEIGHT[key.split(":")[0]] if kind == "tracker" else WEIGHT[kind]
        for i, a in enumerate(ds):
            for b in ds[i + 1:]:
                e = edges.setdefault((a, b), {"a": a, "b": b, "signals": [], "weight": 0.0})
                e["signals"].append({"kind": kind, "value": key, "shared_by": len(ds)})
                e["weight"] = 1 - (1 - e["weight"]) * (1 - w)
    return list(edges.values())


def clusters(session, min_weight=STRONG):
    """Connected components over strong links (shared tracking ID or certificate, or several weaker signals together)."""
    es = [e for e in links(session) if e["weight"] >= min_weight]
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for e in es:
        parent[find(e["a"])] = find(e["b"])
    groups = defaultdict(set)
    for e in es:
        groups[find(e["a"])].update((e["a"], e["b"]))
    out = []
    for root, ds in groups.items():
        inner = [e for e in es if e["a"] in ds]
        out.append({"domains": sorted(ds), "size": len(ds), "links": inner,
                    "signals": sorted({s["kind"] + ":" + s["value"] for e in inner for s in e["signals"]})})
    return sorted(out, key=lambda c: -c["size"])


def xray(session, domain, live=True, transport=None):
    """One domain's picture: its latest snapshot (or a live one, not stored) and its operator network."""
    from core.models import InfraSnapshot
    d = norm_domain(domain)
    s = session.query(InfraSnapshot).filter_by(domain=d).order_by(InfraSnapshot.at.desc()).first()
    if s is None and live:
        s = snapshot(session, d, transport, source="live")
        session.expunge(s)    # a live look-up is not kept: we don't log what people look up
    if s is None:
        return None
    net = next((c for c in clusters(session) if d in c["domains"]), None)
    hist = session.query(InfraSnapshot).filter_by(domain=d).order_by(InfraSnapshot.at).all()
    return {"domain": d, "snapshot": _snap_dict(s), "network": net,
            "history": [{"at": h.at.isoformat(), "ips": h.ips, "ns": h.ns, "trackers": h.trackers} for h in hist]}


def _snap_dict(s):
    return {"at": s.at.isoformat() if s.at else None, "status": s.status, "title": s.title, "ips": s.ips, "ns": s.ns, "mx": s.mx,
            "trackers": s.trackers, "cert_names": (s.cert_names or [])[:60], "registrar": s.registrar, "registered": s.registered}
