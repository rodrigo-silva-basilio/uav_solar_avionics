"""Averaged state-space model of the synchronous buck converter.

State x = [I_L, Vout], input d (duty cycle, 0 to 1). Continuous conduction:

    dI_L/dt  = (d * Vin - Vout - R_L * I_L) / L
    dVout/dt = (I_L - i_load(Vout)) / C

Both integrators share the same right-hand side: solve_ivp (variable step)
for offline analysis and fixed-step RK4 for deterministic real-time use.
Vin is a constant here. src/hitl/hitl_plant.py couples it to the PV curve.
The default values are a 48 V string stepped down to a 24 V bus.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
from scipy.integrate import solve_ivp


@dataclass(frozen=True)
class BuckParams:
    L: float = 62e-6     # inductor [H], 60 to 68 uH from the 175 W sizing
    C: float = 100e-6    # output capacitor [F]
    R_L: float = 0.03    # inductor DCR [ohm], target below 30 mohm
    Vin: float = 48.0    # input voltage, PV string [V]
    R_load: float = 3.3  # resistive load [ohm], 7.3 A and 175 W at 24 V


def resistive_load(p: BuckParams) -> Callable[[float], float]:
    """Resistive load, i_load(Vout) = Vout / R_load."""
    def i_load(vout: float) -> float:
        return vout / p.R_load
    return i_load


def make_rhs(p: BuckParams, i_load: Callable[[float], float]):
    """Return the averaged-model RHS f(x, d). Shared by both integrators."""
    def rhs(x: np.ndarray, d: float) -> np.ndarray:
        i_l, vout = x
        di_l = (d * p.Vin - vout - p.R_L * i_l) / p.L
        dvout = (i_l - i_load(vout)) / p.C
        return np.array([di_l, dvout])
    return rhs


def steady_state(p: BuckParams, i_load: Callable[[float], float], d: float):
    """Analytic steady state for a resistive load (i_load is not used)."""
    # 0 = d*Vin - Vout - R_L*I_L ; 0 = I_L - Vout/R_load
    # => Vout = d*Vin / (1 + R_L/R_load), I_L = Vout/R_load
    vout = d * p.Vin / (1.0 + p.R_L / p.R_load)
    return np.array([vout / p.R_load, vout])


def simulate_analysis(p: BuckParams, i_load, d_of_t: Callable[[float], float],
                      t_end: float, x0: np.ndarray, grid: np.ndarray):
    """solve_ivp integration for offline analysis."""
    rhs = make_rhs(p, i_load)
    sol = solve_ivp(
        lambda t, x: rhs(x, d_of_t(t)),
        (0.0, t_end), x0, method="RK45", t_eval=grid,
        max_step=2e-6, rtol=1e-8, atol=1e-10,
    )
    if not sol.success:
        raise RuntimeError(f"analysis integration failed: {sol.message}")
    return sol.y  # shape (2, len(grid))


def rk4_step(rhs, x: np.ndarray, d: float, dt: float) -> np.ndarray:
    """One fixed-step RK4 update. Deterministic, bounded time per call."""
    k1 = rhs(x, d)
    k2 = rhs(x + 0.5 * dt * k1, d)
    k3 = rhs(x + 0.5 * dt * k2, d)
    k4 = rhs(x + dt * k3, d)
    return x + (dt / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def simulate_fixed(p: BuckParams, i_load, d_of_t: Callable[[float], float],
                   t_end: float, x0: np.ndarray, dt: float):
    """Fixed-step RK4 loop, duty held over each step."""
    rhs = make_rhs(p, i_load)
    n = int(round(t_end / dt)) + 1
    t = np.linspace(0.0, t_end, n)
    y = np.empty((2, n))
    x = x0.astype(float).copy()
    y[:, 0] = x
    for k in range(1, n):
        d = d_of_t(t[k - 1])  # zero-order hold
        x = rk4_step(rhs, x, d, dt)
        y[:, k] = x
    return t, y


if __name__ == "__main__":
    p = BuckParams()
    i_load = resistive_load(p)

    # Duty step 0.40 -> 0.50 at t = 1 ms.
    d_lo, d_hi, t_step = 0.40, 0.50, 1e-3

    def d_of_t(t: float) -> float:
        return d_hi if t >= t_step else d_lo

    t_end = 10e-3
    x0 = steady_state(p, i_load, d_lo)  # start at the d = 0.40 equilibrium

    dt = 5e-6  # LC resonance is about 2.0 kHz
    grid = np.arange(0.0, t_end + dt / 2, dt)

    y_var = simulate_analysis(p, i_load, d_of_t, t_end, x0, grid)
    t_fix, y_fix = simulate_fixed(p, i_load, d_of_t, t_end, x0, dt)

    ss_hi = steady_state(p, i_load, d_hi)

    print("Buck averaged-model plant, step response d: 0.40 -> 0.50")
    print(f"  expected steady state @ d=0.50 : I_L={ss_hi[0]:.3f} A, "
          f"Vout={ss_hi[1]:.3f} V")
    print(f"  fixed-step final               : I_L={y_fix[0, -1]:.3f} A, "
          f"Vout={y_fix[1, -1]:.3f} V")

    # Variable-step against fixed-step on the same grid.
    dI = np.max(np.abs(y_var[0] - y_fix[0]))
    dV = np.max(np.abs(y_var[1] - y_fix[1]))
    print(f"  cross-check max |dI_L| = {dI:.3e} A")
    print(f"  cross-check max |dVout| = {dV:.3e} V")
    if dV < 1e-2 and dI < 1e-2:
        print("  cross-check PASS (variable-step and fixed-step agree)")
    else:
        print("  cross-check WARN (deviation above tolerance, investigate)")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
        ax1.plot(t_fix * 1e3, y_fix[1], lw=1.6, label="fixed-step (HITL)")
        ax1.plot(grid * 1e3, y_var[1], "--", lw=1.2, label="variable-step (analysis)")
        ax1.axhline(ss_hi[1], color="gray", ls=":", lw=1, label="steady state")
        ax1.set_ylabel("Vout [V]")
        ax1.legend(fontsize=8)
        ax1.set_title("Buck averaged plant, duty step 0.40 -> 0.50")
        ax2.plot(t_fix * 1e3, y_fix[0], lw=1.6)
        ax2.plot(grid * 1e3, y_var[0], "--", lw=1.2)
        ax2.axhline(ss_hi[0], color="gray", ls=":", lw=1)
        ax2.set_ylabel("I_L [A]")
        ax2.set_xlabel("t [ms]")
        fig.tight_layout()
        fig.savefig("buck_plant_step.png", dpi=140)
        print("  plot saved : buck_plant_step.png")
    except Exception as exc:  # pragma: no cover
        print(f"  (plot skipped: {exc})")
