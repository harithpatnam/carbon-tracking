"""Decarbonization metrics from Ember monthly data."""
import pandas as pd


def annual_metrics(ember: pd.DataFrame, country: str = "Germany") -> pd.DataFrame:
    d = ember[ember["country"] == country]
    # use only complete years
    months = d.groupby(d["date"].dt.year)["date"].nunique()
    full = months[months == 12].index
    d = d[d["date"].dt.year.isin(full)]
    piv = d.pivot_table(index=d["date"].dt.year, columns="series", values="emissions_mtco2", aggfunc="sum")
    out = pd.DataFrame(index=piv.index)
    out.index.name = "year"
    out["fossil_mtco2"] = piv.get("Fossil")
    out["coal_mtco2"] = piv.get("Coal")
    out["gas_mtco2"] = piv.get("Gas")
    out["total_generation_twh"] = piv.get("Total generation")   # NOTE: verify unit/series meaning in Ember docs
    out["fossil_yoy_pct"] = out["fossil_mtco2"].pct_change() * 100
    out["coal_share_of_fossil_pct"] = out["coal_mtco2"] / out["fossil_mtco2"] * 100
    return out.reset_index()


def country_summary(ember: pd.DataFrame, year: int) -> pd.DataFrame:
    d = ember[(ember["date"].dt.year == year) & (ember["series"] == "Fossil")]
    return (d.groupby("country", as_index=False)["emissions_mtco2"].sum()
              .sort_values("emissions_mtco2", ascending=False))
