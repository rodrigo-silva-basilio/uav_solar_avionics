"""
L9 do relatorio_v8.pdf: canto deterministico, seis eixos no extremo favoravel,
janelas de 2018 e 2019 (day 258, SIM_N_DAYS dias).
"""
from config import params
from src.model.simulation import pvgis_daily_profiles
from src.analysis.sensitivity import run_case
from src.analysis.window_sweep import fetch_year

FAVOURABLE = {
    "ETA_MISMATCH_WIRING": 0.99,
    "ETA_CAMBER": 0.96,
    "NOCT_C": 40.0,              # o unico invertido: baixo e favoravel
    "ETA_TRACKING": 0.99,
    "ETA_CONVERSION": 0.98,
    "BATTERY_CAPACITY_AH": 42.2,
}

BASELINE_UNMET_WH = {2018: 291, 2019: 1255}

for year in (2018, 2019):
    ghi, temp = fetch_year(year)
    profiles = pvgis_daily_profiles(ghi, temp, params.SIM_START_DAY, params.SIM_N_DAYS)
    result = run_case(profiles, **FAVOURABLE)
    inverted = result["unmet_wh"] <= 0
    print(f"{year}: unmet={result['unmet_wh']:.0f} Wh "
          f"(baseline {BASELINE_UNMET_WH[year]} Wh)  "
          f"persistent={result['persistent']}  "
          f"{'INVERTEU' if inverted else 'nao inverteu'}")
