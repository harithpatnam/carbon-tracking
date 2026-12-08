"""Central configuration: paths, keys, zone codes, emission factors."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
RAW.mkdir(parents=True, exist_ok=True)
PROC.mkdir(parents=True, exist_ok=True)

ENTSOE_TOKEN = os.getenv("ENTSOE_TOKEN")
EMBER_API_KEY = os.getenv("EMBER_API_KEY")

# Germany-Luxembourg bidding zone (Germany's zone code)
DE_ZONE = "10Y1001A1001A82H"

# Neighbouring zones (EIC codes). Verify against the ENTSO-E EIC list if a call returns no data.
BORDERS = {
    "FR": "10YFR-RTE------C",
    "NL": "10YNL----------L",
    "PL": "10YPL-AREA-----S",
    "CZ": "10YCZ-CEPS-----N",
    "AT": "10YAT-APG------L",
    "CH": "10YCH-SWISSGRIDZ",
    "DK1": "10YDK-1--------W",
    "DK2": "10YDK-2--------M",
    "BE": "10YBE----------2",
    "SE4": "10Y1001A1001A47J",
}
# Zone -> country code used by the grid-intensity API
ZONE_TO_COUNTRY = {"FR": "FR", "NL": "NL", "PL": "PL", "CZ": "CZ", "AT": "AT",
                   "CH": "CH", "DK1": "DK", "DK2": "DK", "BE": "BE", "SE4": "SE"}

# ENTSO-E production types (PSR codes)
PSR_NAMES = {
    "B01": "Biomass", "B02": "Lignite", "B03": "Coal-derived gas", "B04": "Fossil Gas",
    "B05": "Hard Coal", "B06": "Oil", "B07": "Oil shale", "B08": "Peat",
    "B09": "Geothermal", "B10": "Hydro Pumped Storage", "B11": "Hydro Run-of-River",
    "B12": "Hydro Reservoir", "B13": "Marine", "B14": "Nuclear", "B15": "Other renewable",
    "B16": "Solar", "B17": "Waste", "B18": "Wind Offshore", "B19": "Wind Onshore",
    "B20": "Other",
}

# Lifecycle emission factors, gCO2eq/kWh.
# IPCC AR5/AR6 medians where available; lignite, oil, waste, other, coal-derived gas,
# oil shale, peat are ASSUMPTIONS (state this to your manager).
EMISSION_FACTORS = {
    "Biomass": 230, "Lignite": 1050, "Coal-derived gas": 600, "Fossil Gas": 490,
    "Hard Coal": 820, "Oil": 650, "Oil shale": 1000, "Peat": 1000,
    "Geothermal": 38, "Hydro Pumped Storage": 24, "Hydro Run-of-River": 24,
    "Hydro Reservoir": 24, "Marine": 17, "Nuclear": 12, "Other renewable": 50,
    "Solar": 41, "Waste": 400, "Wind Offshore": 12, "Wind Onshore": 11, "Other": 700,
}

# Used ONLY when the grid-intensity API has no data for a neighbour (rough annual averages, gCO2/kWh).
NEIGHBOR_FALLBACK_INTENSITY = {"FR": 55, "NL": 270, "PL": 650, "CZ": 400, "AT": 110,
                               "CH": 40, "DK": 130, "BE": 140, "SE": 30}

EMBER_COUNTRIES = {"DEU": "Germany", "FRA": "France", "POL": "Poland", "NLD": "Netherlands",
                   "DNK": "Denmark", "ESP": "Spain", "ITA": "Italy", "GBR": "United Kingdom"}
