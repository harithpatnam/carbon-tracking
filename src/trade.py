"""Carbon footprint of cross-border electricity trade + consumption-based intensity."""
import pandas as pd
from . import config


def neighbour_intensity(api: pd.DataFrame, hours: pd.DatetimeIndex) -> pd.DataFrame:
    """Hourly intensity per country. API values where present, fallback constant (flagged) otherwise."""
    out = []
    for cc, fallback in config.NEIGHBOR_FALLBACK_INTENSITY.items():
        s = pd.Series(index=hours, dtype=float)
        if not api.empty and (api["country"] == cc).any():
            a = api[api["country"] == cc].drop_duplicates("timestamp_utc").set_index("timestamp_utc")["ci_api"]
            s = a.reindex(hours)
        src = s.notna()
        s = s.fillna(fallback)
        out.append(pd.DataFrame({"timestamp_utc": hours, "country": cc, "ci_neighbour": s.values,
                                 "from_fallback": (~src).values}))
    return pd.concat(out, ignore_index=True)


def trade_footprint(flows: pd.DataFrame, ci_de: pd.Series, ci_nb: pd.DataFrame) -> pd.DataFrame:
    """Per hour & border: import/export MWh and tCO2.  tCO2 = MWh * gCO2/kWh / 1000."""
    f = flows.copy()
    f["hour"] = f["timestamp_utc"].dt.floor("1h")
    f = f.groupby(["hour", "from_zone", "to_zone"], as_index=False)["flow_mw"].mean()
    imp = f[f["to_zone"] == "DE"].rename(columns={"from_zone": "zone", "flow_mw": "import_mwh"})[["hour", "zone", "import_mwh"]]
    exp = f[f["from_zone"] == "DE"].rename(columns={"to_zone": "zone", "flow_mw": "export_mwh"})[["hour", "zone", "export_mwh"]]
    t = imp.merge(exp, on=["hour", "zone"], how="outer").fillna(0.0)
    t["country"] = t["zone"].map(config.ZONE_TO_COUNTRY)
    t = t.merge(ci_nb.rename(columns={"timestamp_utc": "hour"}), on=["hour", "country"], how="left")
    t["ci_de"] = t["hour"].map(ci_de)
    t["import_tco2"] = t["import_mwh"] * t["ci_neighbour"] / 1000      # emissions embedded in imports
    t["export_tco2"] = t["export_mwh"] * t["ci_de"] / 1000             # emissions embedded in exports
    t["net_tco2"] = t["import_tco2"] - t["export_tco2"]
    return t.rename(columns={"hour": "timestamp_utc"})


def consumption_intensity(wide_gen: pd.DataFrame, ci_prod: pd.Series, trade: pd.DataFrame) -> pd.Series:
    """Consumption-based intensity: local production + imports (exports leave with the local mix)."""
    gen_mwh = wide_gen.sum(axis=1)
    imp_mwh = trade.groupby("timestamp_utc")["import_mwh"].sum().reindex(gen_mwh.index).fillna(0.0)
    imp_t = trade.groupby("timestamp_utc")["import_tco2"].sum().reindex(gen_mwh.index).fillna(0.0)
    local_t = gen_mwh * ci_prod / 1000
    return ((local_t + imp_t) / (gen_mwh + imp_mwh) * 1000).rename("ci_consumption")
