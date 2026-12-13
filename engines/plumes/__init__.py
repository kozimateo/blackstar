"""W2 Claim vs Plume: company climate claims next to what satellites and registries measure.

Leaks: Carbon Mapper plume catalogue (methane and CO2 plumes from aircraft and satellites, emission rate in kg/h);
UNEP IMEO MARS notified plumes when published. Plumes within 500 m are grouped into a source; the source's operator is
read from OpenStreetMap (operator/owner tags of facilities within 800 m) and linked to a company.
Emissions per installation: EU ETS verified emissions (Union Registry export, loaded from file or URL).
Claims: Science Based Targets initiative company records (near-term target, net-zero commitment, the target text as
published) and claims extracted from company reports (sentences with net zero / carbon neutral / reduce ... % by ...).
CP01 repeated large leaks at a company claiming net zero or low emissions; CP02 emissions rising while a reduction is
claimed; CP03 green money (green subsidies / bonds) with no measurable drop at the funded sites."""
import logging
import math
import re
import time
from datetime import date, datetime

from core import config

log = logging.getLogger("engines.plumes")
CM = "https://api.carbonmapper.org/api/v1/catalog/plumes/annotated"
EUROPE = (-25.0, 27.0, 45.0, 72.0)
CLAIM_RE = re.compile(r"[^.]*\b(net[- ]zero|carbon[- ]neutral|climate[- ]neutral|reduce[^.]{0,80}\d+\s?%[^.]{0,40}\b20\d\d|"
                      r"μηδενικ\w+ (?:εκπομπ|αποτύπωμ)|κλιματικ\w+ ουδέτερ)[^.]*\.", re.I)
STOP = {"ltd", "limited", "plc", "sa", "s.a.", "ag", "gmbh", "spa", "s.p.a.", "nv", "bv", "inc", "corp", "corporation", "company", "co",
        "group", "holding", "holdings", "the", "a.s.", "as", "ab", "oy", "llc", "srl", "sas", "se", "kft", "zrt"}


def _norm(name):
    w = [x for x in re.findall(r"[a-z0-9]+", (name or "").lower()) if x not in STOP]
    return " ".join(w)


def sync_plumes(session, bbox=EUROPE, gases=("CH4", "CO2"), transport=None, max_pages=40):
    from core.models import Plume
    from ingest.http import client
    have = {k for (k,) in session.query(Plume.plume_id)}
    n = 0
    with client(transport, timeout=90) as c:
        for off in range(0, max_pages * 500, 500):
            params = [("limit", 500), ("offset", off)] + [("bbox", v) for v in bbox]
            r = c.get(CM, params=params)
            if r.status_code != 200:
                log.info("carbon mapper %s %s", r.status_code, r.text[:200])
                break
            items = r.json().get("items") or []
            for it in items:
                if it.get("gas") not in gases or it.get("plume_id") in have or it.get("mission_phase") not in (None, "production"):
                    continue
                lon, lat = (it.get("geometry_json") or {}).get("coordinates") or (None, None)
                if lat is None:
                    continue
                session.add(Plume(plume_id=it["plume_id"], source="carbonmapper", gas=it["gas"], lat=lat, lon=lon,
                                  at=datetime.fromisoformat(it["scene_timestamp"].replace("Z", "+00:00")).replace(tzinfo=None),
                                  rate_kg_h=it.get("emission_auto"), uncertainty_kg_h=it.get("emission_uncertainty_auto"),
                                  platform=(it.get("platform") or "")[:60], sector=(it.get("sector") or it.get("ipcc_sector") or None)))
                have.add(it["plume_id"])
                n += 1
            session.commit()
            if len(items) < 500:
                break
            time.sleep(1)
    return n


def cluster_sources(session, radius_m=500):
    """Group plumes into sources (greedy, 500 m)."""
    from core.models import Plume
    ps = session.query(Plume).order_by(Plume.lat).all()
    cents = []
    for p in ps:
        best = None
        for i, (la, lo, _) in enumerate(cents[-400:], start=max(0, len(cents) - 400)):
            if abs(la - p.lat) < 0.01 and _m(la, lo, p.lat, p.lon) <= radius_m:
                best = i
                break
        if best is None:
            cents.append((p.lat, p.lon, [p]))
            p.source_id = len(cents)
        else:
            cents[best][2].append(p)
            p.source_id = best + 1
    session.flush()
    return len(cents)


def _m(a, b, c, d):
    return math.hypot((a - c) * 111_320, (b - d) * 111_320 * math.cos(math.radians(a)))


def operators(session, min_plumes=2, transport=None, pause=2.0):
    """OSM operator/owner of facilities around each repeated source (Overpass API; ODbL)."""
    from collections import defaultdict
    from core.models import Plume
    from ingest.http import client
    by = defaultdict(list)
    for p in session.query(Plume).filter(Plume.source_id.isnot(None)):
        by[p.source_id].append(p)
    todo = {k: v for k, v in by.items() if len({x.at.date() for x in v}) >= min_plumes and not any(x.operator for x in v)}
    n = fails = 0
    url = config.get("OVERPASS_URL") or "https://overpass-api.de/api/interpreter"
    with client(transport, timeout=120) as c:
        for sid, ps in todo.items():
            lat, lon = sum(p.lat for p in ps) / len(ps), sum(p.lon for p in ps) / len(ps)
            q = f'[out:json][timeout:50];nwr(around:800,{lat:.5f},{lon:.5f})["operator"];out tags center 40;'
            try:
                r = c.post(url, data={"data": q})
                els = r.json().get("elements", []) if r.status_code == 200 else []
                fails = 0
            except Exception as e:  # noqa: BLE001
                log.info("overpass failed: %s", e)
                els, fails = [], fails + 1
                if fails >= 5:
                    log.warning("Overpass unreachable (%s); operators skipped for now", url)
                    break
            names = [e["tags"].get("operator") for e in els if e.get("tags", {}).get("operator")]
            if names:
                op = max(set(names), key=names.count)
                for p in ps:
                    p.operator = op[:200]
                n += 1
            session.commit()
            time.sleep(pause)
    return n


def load_sbti(session, path):
    from core.models import ClimateClaim
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb.worksheets[0]
    hdr, n = None, 0
    session.query(ClimateClaim).filter(ClimateClaim.source == "SBTi").delete()
    for row in ws.iter_rows(values_only=True):
        if hdr is None:
            hdr = row
            continue
        d = dict(zip(hdr, row))
        if not d.get("company_name"):
            continue
        kinds = []
        if (d.get("net_zero_status") or "").strip():
            kinds.append(("net_zero", d.get("net_zero_status"), d.get("net_zero_year")))
        if (d.get("near_term_status") or "").strip():
            kinds.append(("near_term_reduction", d.get("near_term_status"), d.get("near_term_target_year")))
        for kind, status, year in kinds:
            session.add(ClimateClaim(company=str(d["company_name"])[:300], company_norm=_norm(str(d["company_name"]))[:300], source="SBTi",
                                     kind=kind, status=str(status)[:60], target_year=int(year) if isinstance(year, (int, float)) and year else None,
                                     country=(d.get("location") or "")[:60], sector=(d.get("sector") or "")[:120],
                                     quote=(d.get("full_target_language") or "")[:2000], url="https://sciencebasedtargets.org/target-dashboard"))
            n += 1
    session.flush()
    return n


def claims_from_text(session, company, text, url=None, said=None):
    """Climate claims quoted from a company report (annual or sustainability report text)."""
    from core.models import ClimateClaim
    out = []
    for m in CLAIM_RE.finditer(text or ""):
        q = re.sub(r"\s+", " ", m.group(0)).strip()
        if 30 <= len(q) <= 600:
            yr = re.search(r"\b(20[2-9]\d)\b", q)
            cc = ClimateClaim(company=company[:300], company_norm=_norm(company)[:300], source="report", kind="net_zero" if re.search(r"net[- ]zero|neutral|μηδενικ|ουδέτερ", q, re.I) else "reduction",
                              status="claimed", target_year=int(yr.group(1)) if yr else None, quote=q, url=url, said=said)
            session.add(cc)
            out.append(cc)
    session.flush()
    return out


def match_company(session, name, min_score=90):
    """Best SBTi/report claim company for an operator name (token-set ratio on normalised names)."""
    from rapidfuzz import fuzz, process
    from core.models import ClimateClaim
    names = {n for (n,) in session.query(ClimateClaim.company_norm).distinct()}
    nn = _norm(name)
    if not nn or not names:
        return None
    best = process.extractOne(nn, list(names), scorer=fuzz.token_set_ratio)
    if best and best[1] >= min_score and len(best[0]) >= 4 and (len(nn.split()) > 1 or nn == best[0]):
        return best[0]
    return None


def leaks_vs_claims(session, min_rate=100.0, min_days=2):
    """CP01 candidates: repeated large plumes at an operator matched to a company with a climate claim."""
    from collections import defaultdict
    from core.models import ClimateClaim, Plume
    by = defaultdict(list)
    for p in session.query(Plume).filter(Plume.operator.isnot(None), Plume.rate_kg_h >= min_rate):
        by[p.operator].append(p)
    out = []
    for op, ps in by.items():
        days = sorted({p.at.date() for p in ps})
        if len(days) < min_days:
            continue
        comp = match_company(session, op)
        if not comp:
            continue
        claims = session.query(ClimateClaim).filter(ClimateClaim.company_norm == comp).all()
        strong = [c for c in claims if c.kind == "net_zero" or "1.5" in (c.quote or "") or (c.status or "").lower().startswith(("targets set", "validated", "committed"))]
        if not strong:
            continue
        out.append({"operator": op, "company": claims[0].company, "plumes": len(ps), "days": len(days), "first": str(days[0]), "last": str(days[-1]),
                    "mean_kg_h": round(sum(p.rate_kg_h for p in ps) / len(ps)), "max_kg_h": round(max(p.rate_kg_h for p in ps)),
                    "gas": sorted({p.gas for p in ps}), "lat": round(ps[0].lat, 4), "lon": round(ps[0].lon, 4),
                    "claims": [{"kind": c.kind, "status": c.status, "year": c.target_year, "quote": (c.quote or "")[:300], "source": c.source} for c in strong[:4]],
                    "plume_ids": [p.plume_id for p in ps][:20]})
    return sorted(out, key=lambda r: -r["mean_kg_h"] * r["days"])


def load_ets(session, rows):
    """EU ETS verified emissions per installation and year (Union Registry export rows as dicts)."""
    from core.models import EmissionRecord
    n = 0
    for r in rows:
        for k, v in r.items():
            m = re.match(r"VERIFIED_EMISSIONS_(\d{4})", str(k))
            if not m or v in (None, "", "Excluded", "-"):
                continue
            try:
                val = float(v)
            except (TypeError, ValueError):
                continue
            session.add(EmissionRecord(source="EU ETS", installation_id=str(r.get("INSTALLATION_IDENTIFIER") or r.get("INSTALLATION_ID"))[:40],
                                       installation=(r.get("INSTALLATION_NAME") or "")[:300], operator=(r.get("ACCOUNT_HOLDER_NAME") or r.get("PERMIT_HOLDER") or "")[:300],
                                       country=(r.get("REGISTRY_CODE") or "")[:2], year=int(m.group(1)), co2e_t=val))
            n += 1
    session.flush()
    return n


def emission_trends(session, years=3):
    """Per operator: total verified emissions over the last `years` reported years and the yearly change."""
    from collections import defaultdict
    from core.models import EmissionRecord
    by = defaultdict(lambda: defaultdict(float))
    for e in session.query(EmissionRecord):
        by[e.operator][e.year] += e.co2e_t
    out = []
    for op, ys in by.items():
        ks = sorted(ys)[-years:]
        if len(ks) < 2 or ys[ks[0]] <= 0:
            continue
        change = (ys[ks[-1]] / ys[ks[0]]) ** (1 / (ks[-1] - ks[0])) - 1
        out.append({"operator": op, "from": ks[0], "to": ks[-1], "t_from": ys[ks[0]], "t_to": ys[ks[-1]], "per_year": round(change, 4)})
    return out


__all__ = ["sync_plumes", "cluster_sources", "operators", "load_sbti", "claims_from_text", "leaks_vs_claims", "load_ets", "emission_trends", "date"]
