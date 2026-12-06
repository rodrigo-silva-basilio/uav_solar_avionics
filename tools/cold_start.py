"""Cold start with both loops closed: lower duty clamp, KI_CC and margin.

A time-domain model of the two integrators, the minimum selector, the lower
duty clamp and the anti-windup ceiling of control.c (without the notch),
driving the converter from open circuit with zeroed integrators and a stiff
24 V bus.

1. Static check: the clamp V_bus/V_pv + margin is applied after the selector
   and overrides the current loop. A margin of 0.01 commands more than the
   current limit everywhere in the envelope.
2. KI_CC sweep: with the firmware margin of zero the start stalls at
   KI_CC <= 0.1 and reaches the peak from 0.2 upwards.
3. Margin sweep at the design KI_CC.

    python tools/cold_start.py
"""
from __future__ import annotations

import math

# --- plant (params.h) -------------------------------------------------------
L = 47e-6            # [H]
CIN = 128e-6         # [F]
VBUS = 24.0          # [V]
RL = 0.0231          # [Ohm] whole inductor branch

# --- array: pdu_shading's single-diode fit to the C60, rounded ---------------
N_CELLS = 84
CELL_ISC = 6.26
VT = 0.02585
N_IDEALITY = 1.5078
I_SAT = 1.4967e-7

# --- controller ------------------------------------------------------------
TD = 100e-6          # [s] control period
KI_CV = 6.54422      # [duty per volt per second]
KI_CC = 9.66399      # [duty per amp per second]
D_MAX = 0.90
# Not the firmware value (0.0). Used to show the failure mode: at 0.01 the
# start stalls for every KI_CC. Section 3 puts the threshold between 0.005
# and 0.0067.
D_MIN_MARGIN = 0.01
AW_MARGIN = 0.1
I_LIMIT = 14.0
I_TRIP = 22.0

SUBSTEPS = 10        # plant integration steps per control period


def array_current(v_terminal: float, irradiance: float = 1000.0) -> float:
    """Array current [A] at a terminal voltage. Bounded past open circuit."""
    iph = CELL_ISC * irradiance / 1000.0
    if iph <= 0.0:
        return 0.0
    arg = (v_terminal / N_CELLS) / (N_IDEALITY * VT)
    floor = -10.0 * iph
    if arg > 30.0:
        return floor
    i = iph - I_SAT * (math.exp(arg) - 1.0)
    return i if i > floor else floor


def array_mpp(irradiance: float = 1000.0, n: int = 20000) -> tuple[float, float]:
    """Peak power [W] and the voltage it sits at [V]. Swept, not solved."""
    iph = CELL_ISC * irradiance / 1000.0
    best_p = best_v = 0.0
    for k in range(1, n):
        i = iph * k / n
        v = N_CELLS * N_IDEALITY * VT * math.log((iph - i) / I_SAT + 1.0)
        if v * i > best_p:
            best_p, best_v = v * i, v
    return best_p, best_v


def open_circuit_voltage(irradiance: float = 1000.0) -> float:
    iph = CELL_ISC * irradiance / 1000.0
    return N_CELLS * N_IDEALITY * VT * math.log(iph / I_SAT + 1.0)


class Controller:
    """The loops as the firmware implements them."""

    def __init__(self, ki_cc: float = KI_CC, d_min_margin: float = D_MIN_MARGIN,
                 clamp_before_selector: bool = False):
        self.ki_cc = ki_cc
        self.d_min_margin = d_min_margin
        # Apply the lower clamp to each candidate before the selector rather
        # than to the selected duty afterwards.
        self.clamp_before = clamp_before_selector
        self.integ_cv = 0.0
        self.integ_cc = 0.0
        self.duty = 0.0
        self.d_min = 0.0
        self.cc_active = False

    def step(self, v_pv: float, i_out: float, v_ref: float,
             i_limit: float = I_LIMIT) -> float:
        # Since the plant gain is negative, the error is measured minus
        # reference.
        self.integ_cv += KI_CV * TD * (v_pv - v_ref)
        self.integ_cc += self.ki_cc * TD * (i_limit - i_out)

        d_min = min(max(VBUS / max(v_pv, 1.0) + self.d_min_margin, 0.0), D_MAX)
        self.d_min = d_min

        d_cv, d_cc = self.integ_cv, self.integ_cc
        if self.clamp_before:
            d_cv = max(d_cv, d_min)
            d_cc = max(d_cc, d_min)

        d = min(d_cv, d_cc)
        self.cc_active = d_cc <= d_cv
        d = min(max(d, d_min), D_MAX)

        ceiling = d + AW_MARGIN
        self.integ_cv = min(self.integ_cv, ceiling)
        self.integ_cc = min(self.integ_cc, ceiling)

        self.duty = d
        return d


def cold_start(ki_cc: float, seconds: float = 0.25,
               irradiance: float = 1000.0, d_min_margin: float = D_MIN_MARGIN,
               clamp_before: bool = False, v_ref: float | None = None) -> dict:
    """Run from open circuit with zeroed integrators. Returns a summary."""
    p_mpp, v_mpp = array_mpp(irradiance)
    if v_ref is None:
        v_ref = v_mpp

    v_pv = open_circuit_voltage(irradiance)
    i_l = 0.0
    ctrl = Controller(ki_cc, d_min_margin, clamp_before)

    dt = TD / SUBSTEPS
    n = int(seconds / TD)
    i_peak = 0.0
    tripped_at = None

    for k in range(n):
        d = ctrl.step(v_pv, max(i_l, 0.0), v_ref)
        for _ in range(SUBSTEPS):
            dv = (array_current(v_pv, irradiance) - d * i_l) / CIN
            di = (d * v_pv - VBUS - RL * i_l) / L
            v_pv += dv * dt
            i_l += di * dt
        i_peak = max(i_peak, i_l)
        if tripped_at is None and i_l > I_TRIP:
            tripped_at = k * TD

    p_final = v_pv * array_current(v_pv, irradiance)
    return {
        "v_pv": v_pv,
        "i_l": i_l,
        "duty": ctrl.duty,
        "d_min": ctrl.d_min,
        "cc_active": ctrl.cc_active,
        "p_final": p_final,
        "p_mpp": p_mpp,
        "v_mpp": v_mpp,
        "capture": p_final / p_mpp if p_mpp > 0 else 0.0,
        "i_peak": i_peak,
        "tripped_at": tripped_at,
    }


def static_check() -> None:
    """What current the lower clamp commands, against what CC allows."""
    print("=" * 72)
    print("1. THE LOWER DUTY CLAMP AGAINST THE CURRENT LIMIT")
    print("=" * 72)
    print("In steady state i_L = (d*V_pv - V_bus)/R_L, so a lower clamp at")
    print("V_bus/V_pv + margin commands a current of margin*V_pv/R_L.\n")
    print(f"  {'V_pv':>7}{'d_min':>9}{'i_L commanded':>16}"
          f"{'d for 14 A':>12}{'max margin':>12}")
    print("  " + "-" * 56)
    for v in (35.0, 48.0, 58.0, 64.0):
        d_min = VBUS / v + D_MIN_MARGIN
        i_forced = (d_min * v - VBUS) / RL
        d_cc = (VBUS + RL * I_LIMIT) / v
        flag = "  TRIP" if i_forced > I_TRIP else ("  over" if i_forced > I_LIMIT else "")
        print(f"  {v:>7.1f}{d_min:>9.4f}{i_forced:>14.1f} A"
              f"{d_cc:>12.4f}{RL * I_LIMIT / v:>12.5f}{flag}")
    print(f"\n  current limit {I_LIMIT} A, hardware trip {I_TRIP} A")
    print("  margin must satisfy  0 < margin < R_L*I_limit/V_pv,")
    print(f"  that is below {RL * I_LIMIT / 64.0:.5f} across the envelope.")


def sweep_ki_cc() -> None:
    print()
    print("=" * 72)
    print("2. COLD START AGAINST KI_CC")
    print("=" * 72)
    # Firmware margin (0.0) first, then 0.01 to show the failure mode.
    for margin, title in ((0.0, "firmware margin 0.0"),
                          (D_MIN_MARGIN, f"demonstration margin {D_MIN_MARGIN}")):
        print(f"  {title}")
        print(f"  {'KI_CC':>9}{'V_pv':>9}{'i_L':>9}{'duty':>8}"
              f"{'capture':>10}{'peak i':>9}{'verdict':>10}")
        print("  " + "-" * 64)
        for ki in (0.01, 0.03, 0.1, 0.2, 0.3, 1.0, 3.0, 9.66399, 30.0, 100.0):
            r = cold_start(ki, d_min_margin=margin)
            verdict = "reaches" if r["capture"] > 0.98 else "STALLS"
            print(f"  {ki:>9.3g}{r['v_pv']:>9.2f}{r['i_l']:>8.2f} A"
                  f"{r['duty']:>8.4f}{100 * r['capture']:>9.1f}%"
                  f"{r['i_peak']:>8.1f} A{verdict:>10}")
        print()


def sweep_margin() -> None:
    print()
    print("=" * 72)
    print("3. COLD START AGAINST THE LOWER CLAMP MARGIN, at KI_CC = 9.66")
    print("=" * 72)
    print(f"  {'margin':>9}{'V_pv':>9}{'i_L':>9}{'duty':>8}"
          f"{'capture':>10}{'peak i':>9}{'CC held?':>10}")
    print("  " + "-" * 64)
    for m in (0.0, 0.0005, 0.001, 0.002, 0.005, 0.0067, 0.01, 0.02):
        r = cold_start(KI_CC, d_min_margin=m)
        held = "yes" if r["i_l"] <= I_LIMIT * 1.02 else "NO"
        print(f"  {m:>9.4f}{r['v_pv']:>9.2f}{r['i_l']:>8.2f} A"
              f"{r['duty']:>8.4f}{100 * r['capture']:>9.1f}%"
              f"{r['i_peak']:>8.1f} A{held:>10}")


if __name__ == "__main__":
    static_check()
    sweep_ki_cc()
    sweep_margin()
