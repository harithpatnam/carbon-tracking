"""Load-shifting optimizer (linear programming).

For each day: a share `flex` of every hour's load can be moved to any hour within +/- `window` hours
(same day). Objective: minimise sum(moved_MWh * intensity_at_target_hour).
Constraint: no hour may exceed `cap_factor` x the day's original peak (default 1.0 = peak-neutral),
so the algorithm cannot create an unrealistic new peak.
"""
import numpy as np
import pandas as pd
from scipy.optimize import linprog


def optimize_day(load, ci, flex=0.15, window=6, cap_factor=1.0):
    load, ci = np.asarray(load, float), np.asarray(ci, float)
    n = len(load)
    flex_mwh = flex * load
    pairs = [(h, t) for h in range(n) for t in range(max(0, h - window), min(n, h + window + 1))]
    c = np.array([ci[t] for _, t in pairs])

    # each hour's flexible energy must be fully re-placed
    A_eq = np.zeros((n, len(pairs)))
    for k, (h, _) in enumerate(pairs):
        A_eq[h, k] = 1
    # new load at hour t = load_t - flex_t + inflow_t <= cap
    A_ub = np.zeros((n, len(pairs)))
    for k, (_, t) in enumerate(pairs):
        A_ub[t, k] = 1
    cap = max(load.max() * cap_factor, 0)
    b_ub = cap - (load - flex_mwh)
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=flex_mwh, bounds=(0, None), method="highs")
    if not res.success:            # infeasible (e.g. cap too tight) -> no shifting
        return load.copy(), pd.DataFrame(columns=["from_hour", "to_hour", "mwh"])
    x = res.x
    new = load - flex_mwh
    moves = []
    for k, (h, t) in enumerate(pairs):
        new[t] += x[k]
        if h != t and x[k] > 1e-6:
            moves.append((h, t, x[k]))
    return new, pd.DataFrame(moves, columns=["from_hour", "to_hour", "mwh"])


def emissions_t(load_mwh, ci):
    """tCO2 = MWh * gCO2/kWh / 1000"""
    return float(np.sum(np.asarray(load_mwh) * np.asarray(ci)) / 1000)


def run(df: pd.DataFrame, ci_col="ci_calc", flex=0.15, window=6, cap_factor=1.0):
    """df needs timestamp_utc, load_mw, <ci_col> (hourly). Returns (hourly_result, daily_summary, hour_profile)."""
    d = df.dropna(subset=["load_mw", ci_col]).copy()
    d["date"] = d["timestamp_utc"].dt.date
    hourly, daily = [], []
    for date, g in d.groupby("date"):
        if len(g) != 24:           # skip incomplete days (and DST-affected days)
            continue
        g = g.sort_values("timestamp_utc")
        new, _ = optimize_day(g["load_mw"].values, g[ci_col].values, flex, window, cap_factor)
        g = g.assign(load_opt_mw=new)
        base = emissions_t(g["load_mw"], g[ci_col])
        opt = emissions_t(new, g[ci_col])
        daily.append({"date": date, "baseline_tco2": base, "optimized_tco2": opt,
                      "saved_tco2": base - opt, "saved_pct": (base - opt) / base * 100,
                      "shifted_mwh": float(np.abs(new - g["load_mw"].values).sum() / 2)})
        hourly.append(g)
    hourly = pd.concat(hourly) if hourly else pd.DataFrame()
    daily = pd.DataFrame(daily)
    prof = pd.DataFrame()
    if not hourly.empty:
        hourly["hour"] = hourly["timestamp_utc"].dt.hour
        prof = hourly.groupby("hour").agg(avg_intensity=(ci_col, "mean"), avg_load_mw=("load_mw", "mean"),
                                          avg_opt_load_mw=("load_opt_mw", "mean")).reset_index()
        prof["rank"] = prof["avg_intensity"].rank().astype(int)      # 1 = cleanest hour
    return hourly, daily, prof


def recommendations(prof: pd.DataFrame, n=4):
    best = prof.nsmallest(n, "avg_intensity")
    worst = prof.nlargest(n, "avg_intensity")
    return best, worst
