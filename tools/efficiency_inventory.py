"""Energy-weighted conversion efficiency from a complete loss inventory.

The thermal table in the report gives 5.0 W at 14 A into 24 V, a lower bound
that leaves out several datasheet losses. This adds them and weights the
efficiency by the power profile of the base simulation window, to check the
design value ETA_CONVERSION = 0.97.

Loss model at output current I (bus at 24 V):
    fixed   F      gate drive 0.14 W, Qoss 0.26 W, core 0.1 to 0.5 W
    linear  k1*I   high-side switching 0.6 to 1.2 W, Qrr ~0.3 W and dead-time
                   body diode 0.23 W, all at 14 A
    square  k2*I^2 inductor and MOSFET copper at temperature, shunts, traces,
                   input capacitor ESR: ~4.9 W at 14 A
    aux            0.5 W, upstream of the input shunt: outside the measured
                   efficiency but inside the energy balance

Datasheet values: Infineon ISC027N10NM6 rev. 2.2 (Qg 58 nC, Qsw 16.9 nC,
Qoss 107 nC, Qrr 62 nC, Vsd 0.81 V). Core loss has no manufacturer figure
here and is the least certain term.

Result: 0.972 to 0.980 with the auxiliary supply, 0.978 to 0.986 without
it. 0.97 is therefore at the conservative edge.

Run from the repository root: PYTHONPATH=. python3 tools/efficiency_inventory.py
"""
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
