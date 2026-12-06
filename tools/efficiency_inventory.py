"""Energy-weighted conversion efficiency from a complete loss inventory."""
import numpy as np

from config import params
from src.model.simulation import pvgis_daily_profiles
from src.utils.pvgis import fetch_ghi_series, fetch_temp_series

V_BUS = 24.0
I_NOM = 14.0
CASES = {
    # name: (fixed W, linear W/A, square W/A^2)
    "low":  (0.5, 0.08, 0.9 * 4.86 / I_NOM**2),
    "mid":  (0.7, 0.10, 4.86 / I_NOM**2),
    "high": (0.9, 0.12, 5.2 / I_NOM**2),
}


def output_power(p_in, fixed, k1, k2, aux):
    """Solve p_out = p_in - losses(p_out / V_BUS) by fixed-point iteration."""
    p_out = 0.97 * p_in
    for _ in range(30):
        i = p_out / V_BUS
        p_out = p_in - (fixed + k1 * i + k2 * i * i + aux)
    return max(p_out, 0.0)


def main():
    profiles = pvgis_daily_profiles(fetch_ghi_series(), fetch_temp_series(),
                                    params.SIM_START_DAY, params.SIM_N_DAYS)
    # The generation profile already includes ETA_CONVERSION. Undo it to get
    # the converter input power.
    p_in = np.array([f(0.25 * k) for f in profiles for k in range(96)])
    p_in = p_in / params.ETA_CONVERSION
    p_in = p_in[p_in > 1.0]
    print(f"peak converter input over the window: {p_in.max():.1f} W")
    for name, (fixed, k1, k2) in CASES.items():
        for aux in (0.0, 0.5):
            p_out = np.array([output_power(x, fixed, k1, k2, aux) for x in p_in])
            print(f"  {name:<5} aux {aux:.1f} W: energy-weighted eta "
                  f"{p_out.sum() / p_in.sum():.4f}")


if __name__ == "__main__":
    main()
