"""M2 Copy-Paste Consultants flags. K01 copied share > 30% (strong > 60%); K02 the same report sold to several buyers;
K03 € per original page far above the sector norm; K04 likely AI-generated (weak, never alone)."""
from core.models import ConsultReport
from detectors.base import Detector, fingerprint, register
from engines.copypaste import sector_norms

INNOCENT = ["Quoted legal texts, standards or the buyer's own earlier documents may be reused on purpose",
            "Annexes that reproduce public data or regulations", "A framework contract may deliver the same study to several bodies by design"]


def _ents(r):
    return [r.buyer_id, r.supplier_id]


@register
class K01Copied(Detector):
    id, family, version = "K01", "K", "1.0"
    record_types = {"consult_report"}
    description = "Share of copied text above 30% (strong above 60%)"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        for r in session.query(ConsultReport).filter(ConsultReport.copied_share > 0.30):
            top = (r.sources or [{}])[0]
            yield {"fingerprint": fingerprint(r.source_key), "entity_ids": _ents(r), "refs": {"consult_report": r.id, "contract": r.contract_id},
                   "strength": 0.65 if r.copied_share > 0.60 else 0.45, "value_eur": r.value_eur,
                   "metrics": {"copied_share": r.copied_share, "words": r.words, "pages": r.pages, "sources": len(r.sources or []),
                               "top_source": top.get("title"), "top_source_kind": top.get("kind"), "top_share": top.get("share")},
                   "summary": f"{r.copied_share:.0%} of “{(r.title or 'report')[:80]}” matches earlier text (top source: {top.get('title')})"}


@register
class K02SoldTwice(Detector):
    id, family, version = "K02", "K", "1.0"
    record_types = {"consult_report"}
    description = "The same report sold to several buyers"
    innocent_reasons = INNOCENT

    def run(self, session, ctx):
        reps = {r.id: r for r in session.query(ConsultReport).filter(ConsultReport.sources.isnot(None))}
        for r in reps.values():
            for s in r.sources or []:
                if s.get("kind") != "report" or s.get("share", 0) < 0.6 or s.get("reverse_share", 0) < 0.6:
                    continue
                oid = int(s["ref"].split(":")[1])
                o = reps.get(oid)
                if not o or o.buyer_name == r.buyer_name or oid > r.id:   # report each pair once
                    continue
                yield {"fingerprint": fingerprint(min(r.id, oid), max(r.id, oid)), "entity_ids": _ents(r) + _ents(o),
                       "refs": {"consult_report": [o.id, r.id]}, "strength": 0.6, "value_eur": (r.value_eur or 0) + (o.value_eur or 0) or None,
                       "metrics": {"share": s["share"], "reverse_share": s["reverse_share"], "buyers": [o.buyer_name, r.buyer_name],
                                   "suppliers": [o.supplier_name, r.supplier_name]},
                       "summary": f"Near-identical report delivered to {o.buyer_name} and {r.buyer_name} ({s['share']:.0%} / {s['reverse_share']:.0%} shared)"}


@register
class K03PricePerPage(Detector):
    id, family, version = "K03", "K", "1.0"
    record_types = {"consult_report"}
    description = "Cost per original page far above the sector norm"
    innocent_reasons = INNOCENT + ["Fieldwork, surveys, data collection or legal work are not visible as pages"]

    def run(self, session, ctx):
        norms = sector_norms(session)
        for r in session.query(ConsultReport).filter(ConsultReport.eur_per_original_page.isnot(None)):
            n = norms.get((r.cpv or "")[:2])
            if not n or r.eur_per_original_page < 3 * n["median"]:
                continue
            yield {"fingerprint": fingerprint(r.source_key), "entity_ids": _ents(r), "refs": {"consult_report": r.id},
                   "strength": 0.35, "value_eur": r.value_eur, "baseline": n,
                   "metrics": {"eur_per_original_page": r.eur_per_original_page, "sector_median": round(n["median"], 2), "sector_reports": n["n"]},
                   "summary": f"€{r.eur_per_original_page:,.0f} per original page vs sector median €{n['median']:,.0f} ({n['n']} reports)"}


@register
class K04LikelyAI(Detector):
    id, family, version = "K04", "K", "1.0"
    record_types = {"consult_report"}
    description = "Likely AI-generated text (weak signal, never enough alone)"
    innocent_reasons = ["Plain, uniform writing style", "Translation tools", "AI help with editing is not wrongdoing by itself"]

    def run(self, session, ctx):
        for r in session.query(ConsultReport).filter(ConsultReport.ai_score >= 0.7):
            yield {"fingerprint": fingerprint(r.source_key), "entity_ids": _ents(r), "refs": {"consult_report": r.id},
                   "strength": 0.1, "metrics": {"ai_score": r.ai_score},
                   "summary": f"Writing pattern typical of AI-generated text (score {r.ai_score:.2f}; weak signal)"}
