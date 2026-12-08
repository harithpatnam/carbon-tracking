"""Run: streamlit run src/dashboard.py   (from project root)"""
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config, decarbonization, optimizer  # noqa: E402

P = config.PROC
st.set_page_config(page_title="Carbon Tracker - Germany", layout="wide")
st.title("🇩🇪 Carbon-aware energy analytics (Germany first)")


@st.cache_data
def load_csv(name, **kw):
    f = P / name
    return pd.read_csv(f, **kw) if f.exists() else None


ds = load_csv("dataset.csv", parse_dates=["timestamp_utc"])
tf = load_csv("trade_footprint.csv", parse_dates=["timestamp_utc"])
em = load_csv("ember_emissions.csv", parse_dates=["date"])
if ds is None:
    st.error("No data yet. Run:  python -m src.pipeline --start 2024-01-01 --end 2024-03-31")
    st.stop()

t1, t2, t3, t4, t5 = st.tabs(["1 Real-time intensity", "2 Emissions by country",
                              "3 Trade footprint", "4 Decarbonization", "5 Recommendations"])

with t1:
    c = st.columns(4)
    c[0].metric("Avg load (MW)", f"{ds.load_mw.mean():,.0f}")
    c[1].metric("Avg intensity (calc)", f"{ds.ci_calc.mean():.0f} g/kWh")
    c[2].metric("Cleanest hour seen", f"{ds.ci_calc.min():.0f} g/kWh")
    c[3].metric("Renewable share", f"{ds.renewable_pct.mean():.0f} %")
    cols = [x for x in ["ci_calc", "ci_consumption", "ci_api"] if x in ds and ds[x].notna().any()]
    st.plotly_chart(px.line(ds, x="timestamp_utc", y=cols, title="Carbon intensity (gCO2/kWh): own calc vs consumption-based vs 3rd-party API"),
                    use_container_width=True)
    fuels = [c for c in ds.columns if c in config.EMISSION_FACTORS]
    st.plotly_chart(px.area(ds, x="timestamp_utc", y=fuels, title="Generation mix (MW)"), use_container_width=True)
    if "ci_api" in ds and ds.ci_api.notna().any():
        v = ds.dropna(subset=["ci_calc", "ci_api"])
        st.caption(f"Validation vs API: correlation {v.ci_calc.corr(v.ci_api):.2f}, mean abs. diff {abs(v.ci_calc - v.ci_api).mean():.0f} g/kWh. "
                   "Own calculation uses the emission factors in src/config.py.")

with t2:
    if em is None:
        st.info("Run the pipeline without --skip-ember to load Ember data.")
    else:
        years = sorted(em.date.dt.year.unique())
        y = st.selectbox("Year", years, index=len(years) - 2 if len(years) > 1 else 0)
        cs = decarbonization.country_summary(em, y)
        st.plotly_chart(px.bar(cs, x="country", y="emissions_mtco2", title=f"Power-sector fossil emissions {y} (MtCO2, may be partial year)"),
                        use_container_width=True)
        ctry = st.selectbox("Country / fuel trend", sorted(em.country.unique()), index=sorted(em.country.unique()).index("Germany") if "Germany" in set(em.country) else 0)
        s = st.selectbox("Series", sorted(em.series.unique()))
        st.plotly_chart(px.line(em[(em.country == ctry) & (em.series == s)], x="date", y="emissions_mtco2"), use_container_width=True)

with t3:
    if tf is None:
        st.info("No flow data.")
    else:
        by = tf.groupby("zone")[["import_mwh", "export_mwh", "import_tco2", "export_tco2", "net_tco2"]].sum().reset_index()
        st.dataframe(by.round(0), use_container_width=True)
        st.plotly_chart(px.bar(by, x="zone", y=["import_tco2", "export_tco2"], barmode="group",
                               title="Emissions embedded in imports / exports (tCO2)"), use_container_width=True)
        if tf["from_fallback"].any():
            st.warning("Some neighbour intensities use fixed fallback values (see config.py), not live data.")

with t4:
    if em is None:
        st.info("No Ember data.")
    else:
        ctry = st.selectbox("Country", sorted(em.country.unique()), key="dc",
                            index=sorted(em.country.unique()).index("Germany") if "Germany" in set(em.country) else 0)
        am = decarbonization.annual_metrics(em, ctry)
        st.dataframe(am.round(1), use_container_width=True)
        if not am.empty:
            st.plotly_chart(px.bar(am, x="year", y="fossil_mtco2", title="Annual fossil power emissions (MtCO2)"), use_container_width=True)
            st.plotly_chart(px.line(am, x="year", y="coal_share_of_fossil_pct", markers=True, title="Coal share of fossil emissions (%)"), use_container_width=True)

with t5:
    st.subheader("Load-shifting recommendation")
    a, b, c = st.columns(3)
    flex = a.slider("Flexible share of load (%)", 0, 40, 15) / 100
    window = b.slider("Max shift window (± hours)", 1, 12, 6)
    base = c.selectbox("Intensity signal", [x for x in ["ci_calc", "ci_consumption", "ci_api"] if x in ds and ds[x].notna().any()])
    hourly, daily, prof = optimizer.run(ds, ci_col=base, flex=flex, window=window)
    if daily.empty:
        st.warning("Need at least one complete 24-hour day.")
    else:
        k = st.columns(3)
        k[0].metric("CO2 saved", f"{daily.saved_tco2.sum():,.0f} t")
        k[1].metric("Saving vs baseline", f"{daily.saved_tco2.sum() / daily.baseline_tco2.sum() * 100:.2f} %")
        k[2].metric("Energy shifted", f"{daily.shifted_mwh.sum():,.0f} MWh")
        best, worst = optimizer.recommendations(prof)
        st.success("Best hours to consume (UTC): " + ", ".join(f"{int(h):02d}:00" for h in best.hour.sort_values()))
        st.error("Avoid (UTC): " + ", ".join(f"{int(h):02d}:00" for h in worst.hour.sort_values()))
        st.plotly_chart(px.line(prof, x="hour", y=["avg_load_mw", "avg_opt_load_mw"], title="Average daily load: baseline vs optimized (MW)"), use_container_width=True)
        st.plotly_chart(px.bar(prof, x="hour", y="avg_intensity", title="Average intensity by hour of day (gCO2/kWh)"), use_container_width=True)
        st.plotly_chart(px.bar(daily, x="date", y="saved_tco2", title="Daily CO2 saved (t)"), use_container_width=True)
        st.caption("Peak-neutral LP: flexible load moves only within the same day and never above that day's original peak.")
