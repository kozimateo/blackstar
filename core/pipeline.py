"""The always-on chain (spec section 13.2): new records -> entity resolution -> only the detectors that read those
record types -> rescore cases -> alert when a case crosses a tier."""
import importlib
import pkgutil

from core.cases import build_cases
from core.resolve import resolve


def load_detectors():
    import detectors
    for m in pkgutil.iter_modules(detectors.__path__):
        if m.name != "base":
            importlib.import_module(f"detectors.{m.name}")
    from detectors.base import REGISTRY
    return REGISTRY


def on_new_records(session, record_types, entity_ids=None, channels=None, ctx=None):
    from detectors.base import run_detectors
    load_detectors()
    res = {"resolve": resolve(session, entity_ids) if entity_ids is not None else None}
    res["detectors"] = run_detectors(session, record_types=record_types, ctx=ctx)
    res["tier_changes"] = [(c.id, old, new) for c, old, new in build_cases(session, channels=channels)]
    return res
