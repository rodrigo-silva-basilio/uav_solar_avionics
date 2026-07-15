"""Runner do cap-check (estado C) sobre a corrida real de setembro do v1.

Reproduz a construcao v1 do main (fetch_ghi_series -> pvgis_daily_profiles ->
simulate_persistence) e corre o comparador diferencial com/sem teto de colheita.

Uso:
    python -m src.analysis.run_cap_check --p-cap 175
    python -m src.analysis.run_cap_check --p-cap 175 --margin-eps 0.005

--p-cap em WATTS, no no da colheita (saida do array via MPPT) = o teu numero
provisorio do Nivel 1. E orientacao, nao veredicto (relatorio usa Nivel 1.5).
"""
from __future__ import annotations

import argparse

from config import params
from src.analysis.cap_check import print_cap_check, run_cap_check
from src.model.simulation import pvgis_daily_profiles
from src.utils.pvgis import fetch_ghi_series, fetch_temp_series


def build_profiles():
    """Mesma corrida v1 do main: Pampilhosa, setembro, SIM_N_DAYS dias."""
    ghi = fetch_ghi_series()
    temp = fetch_temp_series()
    return pvgis_daily_profiles(ghi, temp, params.SIM_START_DAY, params.SIM_N_DAYS)


def main() -> None:
    ap = argparse.ArgumentParser(description="Cap-check diferencial do estado C.")
    ap.add_argument("--p-cap", type=float, required=True,
                    help="Teto de colheita [W] (Nivel 1 provisorio).")
    ap.add_argument("--margin-eps", type=float, default=0.005,
                    help="Tolerancia na margem de SoC (fraccao; 0.005 = 0.5 pp).")
    ap.add_argument("--harvest-bite-rel", type=float, default=0.01,
                    help="Fraccao de colheita cortada p/ contar como 'morde' (0.01 = 1 pct).")
    args = ap.parse_args()

    print(f"corrida v1: Pampilhosa ({params.LATITUDE}, {params.LONGITUDE}), "
          f"dia {params.SIM_START_DAY}, {params.SIM_N_DAYS} dias, "
          f"arranque SoC = MAX_SOC")
    profiles = build_profiles()
    res = run_cap_check(profiles, p_cap=args.p_cap)
    print_cap_check(res, harvest_bite_rel=args.harvest_bite_rel,
                    margin_eps=args.margin_eps)


if __name__ == "__main__":
    main()
