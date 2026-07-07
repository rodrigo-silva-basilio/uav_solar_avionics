"""Entry point for the solar-UAV energy model v0."""

from __future__ import annotations

from config import params
from src.model.panel import clear_sky_power
from src.model.simulation import simulate_day
from src.utils.plotting import plot_day


def _print_day(label: str, result: dict) -> None:
    s = result["summary"]
    print(f"\n=== {label} ===")
    print(f"Daily generation : {s['generated_wh']:8.1f} Wh")
    print(f"Daily balance    : {s['balance_wh']:+8.1f} Wh")
    print(f"Minimum SoC      : {s['min_soc'] * 100:6.1f} %   (floor = {params.MIN_SOC * 100:.0f}%)")
    print(f"Persistent (1d)  : {s['persistent']}")


def main() -> None:
    # Corre apenas o modelo teórico de viabilidade base (v0)
    v0_result = simulate_day(clear_sky_power)
    
    # 1. Imprime os números duros no terminal
    _print_day("v0 clear-sky (half-sine)", v0_result)
    
    # 2. Gera a prova visual
    plot_day(v0_result, save_path="v0_clear_sky.png")


if __name__ == "__main__":
    main()