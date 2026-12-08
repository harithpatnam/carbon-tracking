# Carbon Tracker – Germany first

Carbon-aware analytics: (1) real-time carbon intensity, (2) emissions by country, (3) carbon footprint of
cross-border trade, (4) decarbonization metrics, and a load-shifting algorithm that recommends when to use power.

## Setup (VS Code terminal, project root)
```
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env   -> paste NEW keys
python tests/test_core.py        # sanity check, no keys needed
python -m src.pipeline --start 2024-01-01 --end 2024-01-08   # start small (1 week)
streamlit run src/dashboard.py
```
Then widen to `--start 2024-01-01 --end 2024-04-01`.

## Layout
| File | Purpose |
|---|---|
| src/config.py | keys, zone codes, emission factors (edit assumptions here) |
| src/entsoe.py | ENTSO-E client + XML parser (load, generation, all borders both ways) |
| src/gridapi.py | 3rd-party intensity API (cross-check + neighbour intensity) |
| src/ember.py | Ember monthly emissions, several countries |
| src/intensity.py | intensity = Σ(MW×EF)/ΣMW |
| src/trade.py | tCO2 embedded in imports/exports, consumption-based intensity |
| src/decarbonization.py | YoY, coal share, per-country summary |
| src/optimizer.py | LP load shifting (flex %, window, peak-neutral) |
| src/pipeline.py | runs everything, writes data/processed/*.csv |
| src/dashboard.py | Streamlit app with 5 tabs |

## Assumptions to state to your manager
- ENTSO-E gives power, not emissions: intensity is calculated with the factors in config.py (IPCC lifecycle medians; lignite/oil/waste/other are assumptions).
- The grid-intensity API is third-party: cross-check only.
- Ember is monthly: used for trends, not real time.
- Neighbour intensities fall back to fixed averages when the API has no data (flagged in the dashboard).
- Optimizer shifts within the same day and never creates a new peak; it assumes shiftable load can move to any hour in the window.
