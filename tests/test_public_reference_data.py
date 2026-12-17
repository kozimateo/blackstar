"""Exercise the data that must ship with the application, offline."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_release_assets():
    installer = ROOT / "deploy/install-base.sh"
    subprocess.run(["bash", "-n", str(installer)], check=True)
    script = installer.read_text()
    for name in ["engines/mirrorgap/data/chp.json","engines/profitshift/data/cit_rates.json","engines/profitshift/data/lists.json"]:
        assert name in script
        assert json.loads((ROOT / name).read_text())
    assert "--exclude 'data/'" in script


def test_common_priority_snapshot():
    from engines.mirrorgap import chp
    items = chp()["items"]
    assert len(items) == len({item["hs6"] for item in items}) == 50
    assert {item["tier"] for item in items} == {"1", "2", "3A", "3B", "4A", "4B"}
    for item in items:
        assert len(item["hs6"]) == 6 and item["hs6"].isdigit() and item["label"]


def test_tax_table_coverage():
    from engines.profitshift import rates, lists, statutory
    assert statutory("IRL", 2025) == 12.5
    assert statutory("ZZZ", 2025) is None
    for iso, observations in rates().items():
        assert len(iso) == 3 and observations and all(0 <= v <= 100 for v in observations.values())
    assert "CYM" in lists()["zero_or_near_zero_cit"]["iso3"]
