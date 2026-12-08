"""Run: python -m pytest -q   (or: python tests/test_core.py)"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import entsoe, intensity, optimizer, config

S = ROOT / "sample_xml"


def test_parse_load():
    df = entsoe.parse_xml((S / "load_response.xml").read_text(encoding="utf-8"))
    assert len(df) == 96 and df["mw"].between(20000, 90000).all()


def test_parse_generation_fuels_and_pumped():
    df = entsoe.parse_xml((S / "generation_response.xml").read_text(encoding="utf-8"))
    df["fuel"] = df["psr"].map(config.PSR_NAMES)
    assert "Lignite" in set(df["fuel"])                       # B02 must be lignite
    lig = df[df["fuel"] == "Lignite"]["mw"].mean()
    assert lig > 2000                                          # lignite is ~3 GW, not ~0.4 GW (that was oil)
    assert set(df[df["fuel"] == "Hydro Pumped Storage"]["direction"]) == {"gen", "consume"}


def test_parse_flows():
    df = entsoe.parse_xml((S / "flows_response.xml").read_text(encoding="utf-8"))
    assert len(df) == 24 and abs(df["mw"].iloc[0] - 1409.7355) < 1e-3


def test_intensity_range():
    gen = entsoe.parse_xml((S / "generation_response.xml").read_text(encoding="utf-8"))
    gen["fuel"] = gen["psr"].map(config.PSR_NAMES)
    ci = intensity.production_intensity(intensity.hourly_generation(gen))
    assert 50 < ci.mean() < 500, ci.mean()
    print("calculated mean intensity 1 Jan 2024:", round(ci.mean(), 1), "g/kWh")


def test_optimizer_properties():
    rng = np.random.default_rng(0)
    h = np.arange(24)
    load = 50000 + 10000 * np.sin((h - 8) / 24 * 2 * np.pi) + rng.normal(0, 300, 24)
    ci = 300 + 150 * np.cos((h - 14) / 24 * 2 * np.pi)       # cleanest around midday... or night
    new, moves = optimizer.optimize_day(load, ci, flex=0.2, window=6)
    assert abs(new.sum() - load.sum()) < 1e-3                  # energy conserved
    assert new.max() <= load.max() + 1e-6                      # no new peak
    assert optimizer.emissions_t(new, ci) <= optimizer.emissions_t(load, ci) + 1e-9
    new0, _ = optimizer.optimize_day(load, ci, flex=0.0)
    assert np.allclose(new0, load)                             # no flexibility -> no change


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)
