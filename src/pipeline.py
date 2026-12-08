"""End-to-end data pipeline.

Usage (from project root):
    python -m src.pipeline --start 2024-01-01 --end 2024-03-31
    python -m src.pipeline --start 2024-01-01 --end 2024-03-31 --skip-entsoe   # reuse saved CSVs
"""
import argparse
from datetime import datetime, timezone

import pandas as pd

from . import config, entsoe, ember, gridapi, intensity, trade


def _d(s):
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True, help="exclusive, YYYY-MM-DD")
    ap.add_argument("--skip-entsoe", action="store_true")
    ap.add_argument("--skip-ember", action="store_true")
    a = ap.parse_args()
    start, end = _d(a.start), _d(a.end)
    P = config.PROC

    if not a.skip_entsoe:
        print("1/4 ENTSO-E load");       entsoe.get_load(start, end).to_csv(P / "load.csv", index=False)
        print("2/4 ENTSO-E generation"); entsoe.get_generation(start, end).to_csv(P / "generation.csv", index=False)
        print("3/4 ENTSO-E flows");      entsoe.get_flows(start, end).to_csv(P / "flows.csv", index=False)
    load = pd.read_csv(P / "load.csv", parse_dates=["timestamp_utc"])
    gen = pd.read_csv(P / "generation.csv", parse_dates=["timestamp_utc"])
    flows = pd.read_csv(P / "flows.csv", parse_dates=["timestamp_utc"])

    print("4/4 Grid-intensity API (cross-check + neighbours)")
    api_frames = [gridapi.fetch_country(cc, start, end) for cc in ["DE"] + list(config.NEIGHBOR_FALLBACK_INTENSITY)]
    api = pd.concat(api_frames, ignore_index=True)
    api.to_csv(P / "intensity_api.csv", index=False)

    # --- core calculations
    wide = intensity.hourly_generation(gen)
    ci_prod = intensity.production_intensity(wide)
    ren = intensity.renewable_share(wide)
    hours = wide.index
    ci_nb = trade.neighbour_intensity(api, hours)
    tf = trade.trade_footprint(flows, ci_prod, ci_nb) if not flows.empty else pd.DataFrame()
    ci_cons = trade.consumption_intensity(wide, ci_prod, tf) if not tf.empty else ci_prod.rename("ci_consumption")

    load_h = load.set_index("timestamp_utc")["load_mw"].resample("1h").mean()
    ds = pd.concat([load_h, ci_prod, ci_cons, ren], axis=1).reset_index().rename(columns={"index": "timestamp_utc"})
    de_api = api[api["country"] == "DE"].drop_duplicates("timestamp_utc").set_index("timestamp_utc")["ci_api"]
    ds["ci_api"] = ds["timestamp_utc"].map(de_api)
    ds = ds.merge(wide.reset_index(), on="timestamp_utc", how="left")
    ds.to_csv(P / "dataset.csv", index=False)
    if not tf.empty:
        tf.to_csv(P / "trade_footprint.csv", index=False)
    ci_nb.to_csv(P / "neighbour_intensity.csv", index=False)

    if ds["ci_api"].notna().any():
        v = ds.dropna(subset=["ci_calc", "ci_api"])
        print(f"Validation vs API: MAE={abs(v.ci_calc - v.ci_api).mean():.1f} g/kWh, corr={v.ci_calc.corr(v.ci_api):.2f}")

    if not a.skip_ember:
        print("Ember emissions"); ember.fetch().to_csv(P / "ember_emissions.csv", index=False)
    print("Done. Next: streamlit run src/dashboard.py")


if __name__ == "__main__":
    main()
