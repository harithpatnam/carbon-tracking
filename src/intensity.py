"""Hourly carbon intensity calculated from the ENTSO-E generation mix."""
import pandas as pd
from . import config


def hourly_generation(gen: pd.DataFrame) -> pd.DataFrame:
    """Wide table: one column per fuel (MW, hourly mean). Pumped-storage CONSUMPTION is excluded."""
    g = gen[gen["direction"].fillna("gen") != "consume"].copy()
    g["hour"] = g["timestamp_utc"].dt.floor("1h")
    wide = g.groupby(["hour", "fuel"])["mw"].mean().unstack("fuel").fillna(0.0)
    wide.index.name = "timestamp_utc"
    return wide


def production_intensity(wide: pd.DataFrame) -> pd.Series:
    """gCO2eq/kWh = sum(MW_fuel * EF_fuel) / sum(MW_fuel)."""
    unknown = [c for c in wide.columns if c not in config.EMISSION_FACTORS]
    if unknown:
        print(f"WARNING: no emission factor for {unknown}; using 'Other' factor")
    ef = pd.Series({c: config.EMISSION_FACTORS.get(c, config.EMISSION_FACTORS["Other"]) for c in wide.columns})
    total = wide.sum(axis=1).replace(0, float("nan"))
    return ((wide * ef).sum(axis=1) / total).rename("ci_calc")


def renewable_share(wide: pd.DataFrame) -> pd.Series:
    ren = [c for c in ("Solar", "Wind Onshore", "Wind Offshore", "Hydro Run-of-River",
                       "Hydro Reservoir", "Biomass", "Geothermal", "Other renewable") if c in wide.columns]
    return (wide[ren].sum(axis=1) / wide.sum(axis=1).replace(0, float("nan")) * 100).rename("renewable_pct")
