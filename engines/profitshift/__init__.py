"""W7 Profit Shift Radar: where large groups book profits and pay tax, from their own public country-by-country
reports (EU Directive 2021/2101 public CbCR from financial years 2024/25; banks' CRD IV reports since 2014; Australian
and voluntary GRI 207-4 reports). Per company, year and jurisdiction: profit per employee, tax paid per profit, revenue
per employee, compared with the group and with the country's real activity (staff).
PS01 profit share far above the staff share in a low-tax jurisdiction; PS02 effective tax rate below 5% where profits
are big; PS03 large intra-group revenue in a secrecy jurisdiction. Companies only; never people."""
import json
import statistics
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"
ISO2_3 = {"AT": "AUT", "BE": "BEL", "BG": "BGR", "HR": "HRV", "CY": "CYP", "CZ": "CZE", "DK": "DNK", "EE": "EST", "FI": "FIN",
          "FR": "FRA", "DE": "DEU", "GR": "GRC", "EL": "GRC", "HU": "HUN", "IE": "IRL", "IT": "ITA", "LV": "LVA", "LT": "LTU",
          "LU": "LUX", "MT": "MLT", "NL": "NLD", "PL": "POL", "PT": "PRT", "RO": "ROU", "SK": "SVK", "SI": "SVN", "ES": "ESP",
          "SE": "SWE", "GB": "GBR", "US": "USA", "CH": "CHE", "SG": "SGP", "HK": "HKG", "KY": "CYM", "VG": "VGB", "BM": "BMU",
          "JE": "JEY", "GG": "GGY", "IM": "IMN", "AE": "ARE", "BS": "BHS", "PA": "PAN", "MU": "MUS", "MO": "MAC", "PR": "PRI"}


@lru_cache(maxsize=1)
def rates():
    return json.loads((DATA / "cit_rates.json").read_text())["rates"]


@lru_cache(maxsize=1)
def lists():
    return json.loads((DATA / "lists.json").read_text())


def statutory(iso3, year):
    r = rates().get(iso3) or {}
    for y in (str(year), str(year - 1), str(year + 1), str(year - 2)):
        if y in r:
            return r[y]
    return None


def low_tax(iso3, year):
    """Why a jurisdiction counts as low-tax (or None): statutory rate ≤ 12.5%, no CIT, EU-listed, or a documented
    profit-shifting destination."""
    L = lists()
    if iso3 in L["zero_or_near_zero_cit"]["iso3"]:
        return "no general corporate income tax"
    if iso3 in L["eu_non_cooperative"]["iso3"]:
        return "EU list of non-cooperative jurisdictions"
    st = statutory(iso3, year)
    if st is not None and st <= 12.5:
        return f"statutory rate {st:g}%"
    if iso3 in L["conduit_low_effective"]["iso3"]:
        return "documented profit-shifting destination"
    return None


def secrecy(iso3):
    L = lists()
    return iso3 in L["zero_or_near_zero_cit"]["iso3"] or iso3 in L["eu_non_cooperative"]["iso3"]


def load_banks_euto(session, path):
    """EU Tax Observatory banks' CbCR dataset (CRD IV disclosures 2014-2020; values in € million)."""
    import openpyxl
    from core.models import CbcrRow
    from core.resolve import upsert_entity
    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb["DATA"]
    ids, n = {}, 0
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0 or not row[0]:
            continue
        code, country, year, bank, hq, hq_country, nbi, ebt, tax, staff = row[:10]
        if bank not in ids:
            ids[bank] = upsert_entity(session, "company", bank, country=None, attrs={"sector": "bank", "hq": hq}).id
        session.add(CbcrRow(company=bank, company_id=ids[bank], hq=hq, year=int(year), jurisdiction=code, revenue_total=_m(nbi),
                            profit=_m(ebt), tax_accrued=_m(tax), employees=float(staff) if staff not in (None, "") else None,
                            source="EU Tax Observatory banks CbCR (CRD IV)"))
        n += 1
    session.flush()
    return n


def _m(v):
    try:
        return float(v) * 1e6 if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def load_csv(session, rows, source):
    """EU public CbCR template rows: company, hq, year, jurisdiction (ISO), revenue_unrelated, revenue_related,
    revenue_total, profit, tax_paid, tax_accrued, employees, accumulated_earnings, activities (amounts in €)."""
    from core.models import CbcrRow
    n = 0
    for r in rows:
        f = lambda k: float(r[k]) if r.get(k) not in (None, "") else None
        j = (r.get("jurisdiction") or "").upper()
        session.add(CbcrRow(company=r["company"], hq=r.get("hq"), year=int(r["year"]), jurisdiction=ISO2_3.get(j, j),
                            revenue_total=f("revenue_total"), revenue_related=f("revenue_related"), revenue_unrelated=f("revenue_unrelated"),
                            profit=f("profit"), tax_paid=f("tax_paid"), tax_accrued=f("tax_accrued"), employees=f("employees"),
                            activities=r.get("activities"), source=source))
        n += 1
    session.flush()
    return n


def analyse(session, company=None, year=None):
    """Rows per company-year-jurisdiction with shares, ratios and the three flags."""
    from core.models import CbcrRow
    q = session.query(CbcrRow)
    if company:
        q = q.filter(CbcrRow.company == company)
    if year:
        q = q.filter(CbcrRow.year == year)
    groups = {}
    for r in q:
        groups.setdefault((r.company, r.year), []).append(r)
    out = []
    for (comp, yr), rows in groups.items():
        tp = sum(max(0.0, r.profit or 0) for r in rows)
        te = sum(r.employees or 0 for r in rows)
        trev = sum(r.revenue_total or 0 for r in rows)
        if tp <= 0 or te <= 0:
            continue
        gppe = tp / te
        for r in rows:
            ps = max(0.0, r.profit or 0) / tp
            es = (r.employees or 0) / te
            tax = r.tax_paid if r.tax_paid is not None else r.tax_accrued
            etr = (tax / r.profit) if (r.profit and r.profit > 0 and tax is not None) else None
            lt = low_tax(r.jurisdiction, yr)
            d = {"company": comp, "company_id": r.company_id, "year": yr, "jurisdiction": r.jurisdiction, "profit": r.profit, "employees": r.employees,
                 "revenue": r.revenue_total, "tax": tax, "profit_share": round(ps, 4), "staff_share": round(es, 4),
                 "revenue_share": round((r.revenue_total or 0) / trev, 4) if trev else None,
                 "profit_per_employee": round(r.profit / r.employees) if r.profit and r.employees else None,
                 "group_profit_per_employee": round(gppe), "etr": round(etr, 4) if etr is not None else None, "low_tax": lt,
                 "statutory": statutory(r.jurisdiction, yr)}
            d["ps01"] = bool(lt and ps >= 0.02 and ps > 2 * es + 0.005 and (r.profit or 0) >= 10e6)
            d["ps02"] = bool(etr is not None and etr < 0.05 and (r.profit or 0) >= max(50e6, 0.05 * tp))
            rel = r.revenue_related
            d["ps03"] = bool(rel and secrecy(r.jurisdiction) and rel >= 50e6 and r.revenue_total and rel / r.revenue_total >= 0.5)
            out.append(d)
    return out


def ranking(session, year=None):
    """Company ranking: share of profit booked in low-tax jurisdictions vs their share of staff there."""
    rows = analyse(session, year=year)
    by = {}
    for d in rows:
        k = (d["company"], d["year"])
        a = by.setdefault(k, {"company": d["company"], "year": d["year"], "profit_low_tax": 0.0, "staff_low_tax": 0.0, "flags": 0, "jurisdictions": 0})
        a["jurisdictions"] += 1
        if d["low_tax"]:
            a["profit_low_tax"] += d["profit_share"]
            a["staff_low_tax"] += d["staff_share"]
        a["flags"] += d["ps01"] + d["ps02"] + d["ps03"]
    out = list(by.values())
    for a in out:
        a["gap"] = round(a["profit_low_tax"] - a["staff_low_tax"], 4)
        a["profit_low_tax"], a["staff_low_tax"] = round(a["profit_low_tax"], 4), round(a["staff_low_tax"], 4)
    return sorted(out, key=lambda a: -a["gap"])


def magnets(session, year=None):
    """Country 'profit magnet' map: profit booked vs staff there, summed over all reporting groups."""
    rows = analyse(session, year=year)
    by = {}
    for d in rows:
        a = by.setdefault(d["jurisdiction"], {"jurisdiction": d["jurisdiction"], "profit": 0.0, "employees": 0.0, "tax": 0.0, "groups": set()})
        a["profit"] += max(0.0, d["profit"] or 0)
        a["employees"] += d["employees"] or 0
        a["tax"] += d["tax"] or 0
        a["groups"].add(d["company"])
    tp = sum(a["profit"] for a in by.values()) or 1
    te = sum(a["employees"] for a in by.values()) or 1
    out = []
    for a in by.values():
        out.append({"jurisdiction": a["jurisdiction"], "groups": len(a["groups"]), "profit_share": round(a["profit"] / tp, 4),
                    "staff_share": round(a["employees"] / te, 4), "magnet": round((a["profit"] / tp) / max(a["employees"] / te, 1e-4), 2),
                    "etr": round(a["tax"] / a["profit"], 3) if a["profit"] > 0 else None, "low_tax": low_tax(a["jurisdiction"], year or 2020)})
    return sorted(out, key=lambda a: -a["magnet"])


def summary(session):
    rows = analyse(session)
    lt = [d for d in rows if d["low_tax"]]
    tot_p = sum(max(0, d["profit"] or 0) for d in rows) or 1
    tot_e = sum(d["employees"] or 0 for d in rows) or 1
    ppe_lt = [d["profit_per_employee"] for d in lt if d["profit_per_employee"]]
    ppe_rest = [d["profit_per_employee"] for d in rows if not d["low_tax"] and d["profit_per_employee"]]
    return {"rows": len(rows), "profit_share_low_tax": round(sum(max(0, d["profit"] or 0) for d in lt) / tot_p, 4),
            "staff_share_low_tax": round(sum(d["employees"] or 0 for d in lt) / tot_e, 4),
            "median_profit_per_employee_low_tax": statistics.median(ppe_lt) if ppe_lt else None,
            "median_profit_per_employee_elsewhere": statistics.median(ppe_rest) if ppe_rest else None,
            "ps01": sum(d["ps01"] for d in rows), "ps02": sum(d["ps02"] for d in rows), "ps03": sum(d["ps03"] for d in rows)}
