"""W5 Election Fingerprint flags, per region (and per station for EF04/EF05), each with its p-value and context.
Wording: statistical anomaly, needs checking. Never "fraud". Bonferroni-style: p < 0.001 per region and test."""
from detectors.base import Detector, fingerprint, register
from engines import elections as el

INNOCENT = ["Small or special stations (hospitals, military units, ships, prisons) behave differently",
            "Real regional enthusiasm or mobilisation can raise turnout and the winner's share together",
            "Data entry or transcription errors in the published tables"]


def _regions():
    for res in el.saved_all():
        for r in res["regions"]:
            yield res, r


def _flag(det, res, r, key, strength, metrics, summary):
    return {"fingerprint": fingerprint(res["election"], r["region"], key), "entity_ids": [], "strength": strength,
            "refs": {"election": res["election"], "region": r["region"]}, "metrics": {**metrics, "election": res["election"], "region": r["region"],
                                                                                   "stations": r["stations"], "wording": "statistical anomaly, needs checking"},
            "summary": f"{res['election']} · {r['region']}: {summary} (statistical anomaly, needs checking)"}


@register
class EF01Fingerprint(Detector):
    id, family, version = "EF01", "EF", "1.0"
    record_types = {"election_station"}
    description = "Turnout vs winner-share fingerprint smeared towards 100%/100%"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for res, r in _regions():
            e, en = r.get("ef01"), r.get("ef01_national")
            own = bool(e and e["p"] < el.ALPHA and e["observed"] >= 5 and e["observed"] > 3 * e["expected"] and e["corr"] > 0.3)
            nat = bool(en and en["p"] < el.ALPHA and en["observed"] >= 10 and en["observed"] > 3 * en["expected"] and en["share"] >= 0.1)
            if own or nat:
                m = {"own_region": e, "vs_country": en}
                why = (f"{en['observed']} stations ({en['share']:.0%}) above 80% turnout and 80% for the winner vs {en['expected']:.1f} expected from the "
                       f"country's cloud" if nat else f"{e['observed']} stations above 80%/80% vs {e['expected']:.1f} expected from the region's own cloud "
                       f"(turnout-share correlation {e['corr']:.2f})")
                yield _flag(self, res, r, "EF01", 0.55 if own and nat else 0.5, m, why)


@register
class EF02RoundNumbers(Detector):
    id, family, version = "EF02", "EF", "1.0"
    record_types = {"election_station"}
    description = "Too many stations at whole-percent turnout or winner share"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for res, r in _regions():
            e = r.get("ef02")
            if e and e["p"] < el.ALPHA and e["observed"] > 1.2 * e["expected"] and e["excess"] >= 20:
                yield _flag(self, res, r, "EF02", 0.5, e, f"{e['observed']} whole-percent results vs {e["expected"]} expected by chance (z={e.get("z")}, p={e["p"]:.1e})")


@register
class EF03LastDigit(Detector):
    id, family, version = "EF03", "EF", "1.0"
    record_types = {"election_station"}
    description = "Last digits of vote counts not uniform"
    innocent_reasons = INNOCENT + ["Weak test: use only together with others"]

    def run(self, session, ctx):
        for res, r in _regions():
            e = r.get("ef03")
            if e and e["p"] < el.ALPHA:
                yield _flag(self, res, r, "EF03", 0.2, e, f"last digits of {e['n']} counts not uniform (χ²={e['chi2']}, p={e['p']:.1e})")


@register
class EF04FullStations(Detector):
    id, family, version = "EF04", "EF", "1.0"
    record_types = {"election_station"}
    description = "Stations with 100% turnout or 100% for one party"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for res, r in _regions():
            if r.get("ef04_n", 0) >= 3:
                yield _flag(self, res, r, "EF04", 0.35, {"n": r["ef04_n"], "stations": r["ef04"][:50]},
                            f"{r['ef04_n']} stations (≥100 voters) with 100% turnout or 100% for the winner")


@register
class EF05SwingOutlier(Detector):
    id, family, version = "EF05", "EF", "1.0"
    record_types = {"election_station"}
    description = "Change against the station's previous result far beyond the national swing"
    innocent_reasons = INNOCENT + ["Station boundaries or numbering changed between elections"]

    def run(self, session, ctx):
        for res, r in _regions():
            out = r.get("ef05") or []
            if len(out) >= 3:
                yield _flag(self, res, r, "EF05", 0.35, {"n": len(out), "stations": out[:50]}, f"{len(out)} stations moved more than 5 robust SD beyond the national swing")


@register
class EF06ReportingTime(Detector):
    id, family, version = "EF06", "EF", "1.0"
    record_types = {"election_station"}
    description = "Later-reporting stations show a higher winner share"
    innocent_reasons = INNOCENT + ["Rural or large stations report later and vote differently"]

    def run(self, session, ctx):
        for res, r in _regions():
            e = r.get("ef06")
            if e and e["p"] < el.ALPHA and e["rho"] > 0.2:
                yield _flag(self, res, r, "EF06", 0.3, e, f"winner share rises with reporting time (Spearman ρ={e['rho']}, p={e['p']:.1e})")
