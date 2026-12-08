"""ENTSO-E Transparency Platform client + namespace-agnostic XML parser."""
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

from . import config

URL = "https://web-api.tp.entsoe.eu/api"
_RES_MIN = {"PT15M": 15, "PT30M": 30, "PT60M": 60}


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _child(el, name):
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _parse_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)


def parse_xml(xml_text: str) -> pd.DataFrame:
    """Return rows: timestamp_utc, psr, direction ('gen'/'consume'/None), in_domain, out_domain, mw."""
    root = ET.fromstring(xml_text)
    if _local(root.tag).startswith("Acknowledgement"):
        reason = _child(root, "Reason")
        msg = _child(reason, "text").text if reason is not None and _child(reason, "text") is not None else ""
        print(f"  ENTSO-E: no data ({msg})")
        return pd.DataFrame(columns=["timestamp_utc", "psr", "direction", "in_domain", "out_domain", "mw"])

    rows = []
    for ts in root:
        if _local(ts.tag) != "TimeSeries":
            continue
        psr_el = _child(ts, "MktPSRType")
        psr = _child(psr_el, "psrType").text if psr_el is not None else None
        in_dom = _child(ts, "in_Domain.mRID")
        out_dom = _child(ts, "out_Domain.mRID")
        in_dom = in_dom.text if in_dom is not None else None
        out_dom = out_dom.text if out_dom is not None else None
        direction = None
        if _child(ts, "inBiddingZone_Domain.mRID") is not None:
            direction = "gen"        # output of a production type
        elif _child(ts, "outBiddingZone_Domain.mRID") is not None:
            direction = "consume"    # load, or pumped-storage consumption

        for period in ts:
            if _local(period.tag) != "Period":
                continue
            interval = _child(period, "timeInterval")
            start = _parse_iso(_child(interval, "start").text)
            end = _parse_iso(_child(interval, "end").text)
            step = _RES_MIN[_child(period, "resolution").text]
            n = int((end - start).total_seconds() // 60 // step)
            values = {}
            for pt in period:
                if _local(pt.tag) == "Point":
                    values[int(_child(pt, "position").text)] = float(_child(pt, "quantity").text)
            last = None
            for pos in range(1, n + 1):       # curve type A03 omits repeated values -> forward fill
                last = values.get(pos, last)
                if last is None:
                    continue
                rows.append((start + timedelta(minutes=(pos - 1) * step), psr, direction, in_dom, out_dom, last))
    df = pd.DataFrame(rows, columns=["timestamp_utc", "psr", "direction", "in_domain", "out_domain", "mw"])
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    return df


def _get(params, retries=4):
    for attempt in range(retries):
        r = requests.get(URL, params=params, timeout=60)
        if r.status_code == 200:
            return r.text
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(2 ** attempt * 2)
            continue
        if r.status_code == 401:
            raise RuntimeError("ENTSO-E 401: token missing/invalid. Check ENTSOE_TOKEN in .env")
        if r.status_code == 400:               # also returned when there is simply no data
            return r.text
        r.raise_for_status()
    raise RuntimeError("ENTSO-E request failed after retries")


def fetch(params: dict, start: datetime, end: datetime, tag: str, chunk_days: int = 30) -> pd.DataFrame:
    """Fetch [start, end) in chunks, cache raw XML in data/raw, return parsed DataFrame."""
    if not config.ENTSOE_TOKEN:
        raise RuntimeError("ENTSOE_TOKEN not set. Copy .env.example to .env and add your token.")
    frames, cur = [], start
    while cur < end:
        nxt = min(cur + timedelta(days=chunk_days), end)
        p = {**params, "securityToken": config.ENTSOE_TOKEN,
             "periodStart": cur.strftime("%Y%m%d%H%M"), "periodEnd": nxt.strftime("%Y%m%d%H%M")}
        text = _get(p)
        (config.RAW / f"{tag}_{cur:%Y%m%d}_{nxt:%Y%m%d}.xml").write_text(text, encoding="utf-8")
        frames.append(parse_xml(text))
        cur = nxt
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def get_load(start, end):
    df = fetch({"documentType": "A65", "processType": "A16",
                "outBiddingZone_Domain": config.DE_ZONE}, start, end, "load")
    out = df.groupby("timestamp_utc", as_index=False)["mw"].mean().rename(columns={"mw": "load_mw"})
    return out


def get_generation(start, end):
    df = fetch({"documentType": "A75", "processType": "A16", "in_Domain": config.DE_ZONE},
               start, end, "generation")
    df["fuel"] = df["psr"].map(config.PSR_NAMES).fillna(df["psr"])
    return df[["timestamp_utc", "fuel", "direction", "mw"]]


def get_flows(start, end):
    """All borders, both directions. Columns: timestamp_utc, from_zone, to_zone, flow_mw."""
    frames = []
    for zone, eic in config.BORDERS.items():
        for frm, to in ((zone, "DE"), ("DE", zone)):
            in_dom = config.DE_ZONE if to == "DE" else eic
            out_dom = eic if to == "DE" else config.DE_ZONE
            print(f"  flows {frm} -> {to}")
            df = fetch({"documentType": "A11", "in_Domain": in_dom, "out_Domain": out_dom},
                       start, end, f"flow_{frm}_{to}")
            if df.empty:
                continue
            df = df[["timestamp_utc", "mw"]].copy()
            df["from_zone"], df["to_zone"] = frm, to
            frames.append(df.rename(columns={"mw": "flow_mw"}))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=["timestamp_utc", "flow_mw", "from_zone", "to_zone"])
