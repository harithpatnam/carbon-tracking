"""Third-party hourly carbon intensity (grid.deknijf.com). Used as a CROSS-CHECK and for neighbour intensity."""
from datetime import timedelta
import pandas as pd
import requests

URL = "https://grid.deknijf.com/v1/intensity"


def fetch_country(country: str, start, end, chunk_days: int = 7) -> pd.DataFrame:
    frames, cur = [], start
    while cur < end:
        nxt = min(cur + timedelta(days=chunk_days), end)
        try:
            r = requests.get(URL, params={"country": country,
                                          "start": cur.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                          "end": nxt.strftime("%Y-%m-%dT%H:%M:%SZ")}, timeout=60)
            r.raise_for_status()
            rows = [{"timestamp_utc": d["timestamp"], "country": country,
                     "ci_api": d["intensity"], "is_estimated": d.get("is_estimated")}
                    for d in r.json().get("data", [])]
            frames.append(pd.DataFrame(rows))
        except Exception as e:  # keep going; fallback values are used downstream
            print(f"  grid API {country} {cur:%Y-%m-%d}: {e}")
        cur = nxt
    if not frames:
        return pd.DataFrame(columns=["timestamp_utc", "country", "ci_api", "is_estimated"])
    df = pd.concat(frames, ignore_index=True)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    return df
