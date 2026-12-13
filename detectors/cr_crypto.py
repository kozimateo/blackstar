"""O5 Crypto Trail flag CR04: money reaching a published (watched) address from sanctioned addresses, mixers or
reported scam addresses within two hops. Only addresses published by their owners are watched."""
from core.models import CryptoAddress
from detectors.base import Detector, fingerprint, register


@register
class CR04DirtyMoneyIn(Detector):
    id, family, version = "CR04", "CR", "1.0"
    record_types = {"crypto_address"}
    description = "Funds reaching a published address from sanctioned, mixer or scam addresses within two hops"
    innocent_reasons = ["Anyone can send funds to a public address (unsolicited 'dusting')", "Exchanges pool many customers in one address",
                        "Old transactions before the sanctions listing"]

    def run(self, session, ctx):
        for w in session.query(CryptoAddress).filter(CryptoAddress.category == "watched", CryptoAddress.exposure.isnot(None)):
            ins = [p for p in (w.exposure or {}).get("paths", []) if p["steps"][0]["direction"] == "in"]
            if not ins:
                continue
            best = min(ins, key=lambda p: p["hops"])
            yield {"fingerprint": fingerprint(w.address, best["end"]), "entity_ids": [w.entity_id], "refs": {"crypto_address": w.id},
                   "strength": 0.8 if best["hops"] == 1 else 0.6, "metrics": {"address": w.address, "label": w.label, "source_url": w.source_url,
                                                                            "paths": ins[:10]},
                   "summary": f"{w.label}: funds from {best['category']} address ({best['label']}) within {best['hops']} hop(s)"}
