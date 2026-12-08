"""Ember monthly power-sector emissions for several European countries."""
import pandas as pd
import requests
from . import config

URL = "https://api.ember-energy.org/v1/power-sector-emissions/monthly"


def fetch(start_month="2019-01", countries=None) -> pd.DataFrame:
    if not config.EMBER_API_KEY:
        raise RuntimeError("EMBER_API_KEY not set in .env")
    rows = []
    for code in (countries or config.EMBER_COUNTRIES):
        r = requests.get(URL, params={"entity_code": code, "start_date": start_month,
                                      "api_key": config.EMBER_API_KEY}, timeout=60)
        if r.status_code != 200:
            print(f"  Ember {code}: HTTP {r.status_code}")
            continue
        for d in r.json().get("data", []):
            rows.append({"date": d["date"], "country_code": d["entity_code"], "country": d["entity"],
                         "series": d["series"], "emissions_mtco2": d["emissions_mtco2"],
                         "share_pct": d["share_of_emissions_pct"]})
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    return df
