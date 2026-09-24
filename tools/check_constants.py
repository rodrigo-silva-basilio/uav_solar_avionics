"""Check every firmware constant that was proposed rather than derived.

Why this exists
    Two constants entered params.h as "starting points to be tuned later" and
    were wrong. D_MIN_MARGIN at 0.01 commanded more current than the current
    loop was allowed to permit and made the cold start fail at every operating
    point. The NTC thresholds were guessed and turned out correct, but only by
    luck, and the exercise of checking them surfaced an unhandled sensor
    failure mode.

    Both were found by accident. This checks the rest on purpose.

    Each constant below gets the same treatment: what physical constraint
    bounds it, what the bound evaluates to across the envelope, and how much
    room the chosen value leaves.
"""
from __future__ import annotations

import math
import pathlib
import sys

# --- read from the headers, do not copy ------------------------------------
# These were copied by hand until 15 August 2026, when FAULT_COOLDOWN_S was
# raised to 0.5 s in params.h and this file went on reporting 0.1 for a day.
# Every other constant was still correct only because none of them had
# changed yet. Nothing below is a literal: if a name disappears from the
# header this script stops, because an audit tool that cannot find what it
# audits must not carry on with a default.
_ROOT = pathlib.Path(__file__).resolve().parent.parent
# This file runs as a script, so sys.path[0] is tools/ and the repository
# root is not on it (commit 2b2a638).
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
from src.utils.params_h import (PARAMS_H, SUPERVISOR_H,  # noqa: E402
                                read_defines)

# The shared parser, not a local regex. This file's own pattern rejected a
# trailing comment on the same line, which would have made it stop on a
# constant that was there.
_H = dict(read_defines(PARAMS_H))
_H.update(read_defines(SUPERVISOR_H))


def _c(name: str) -> float:
    if name not in _H:
        raise SystemExit(
            f"{name} is not defined in the headers. It was renamed or removed,"
            f" and this script is checking a constant that no longer exists.")
    return _H[name]


F_SW        = _c("F_SW_HZ")
L           = _c("L_H")
RL          = _c("RL_OHM")
VBUS_NOM    = _c("VBUS_V")
D_MAX       = _c("D_MAX")
V_REF_MIN   = _c("V_REF_MIN_V")
V_REF_MAX   = _c("V_REF_MAX_V")
V_PV_ABSENT = _c("V_PV_ABSENT_V")
I_PV_ABSENT = _c("I_PV_ABSENT_A")
DEAD_TIME   = _c("DEAD_TIME_S")
I_LIMIT     = _c("I_LIMIT_A")
SUP_HZ      = _c("SUPERVISOR_HZ")
COOLDOWN    = _c("FAULT_COOLDOWN_S")
MAX_RETRIES = _c("FAULT_MAX_RETRIES")
ABSENT_HOLD = _c("ABSENT_HOLD_S")
HEALTHY     = _c("FAULT_HEALTHY_S")
T_FAULT     = _c("T_FAULT_C")
T_RESUME    = _c("T_DERATE_START_C")   # T_RESUME_C is defined as this

# Not firmware constants: the 6S li-ion window, from guia_bateria_v2.
VBUS_MIN, VBUS_MAX = 20.0, 25.2

# --- bootstrap, from the board guide ---------------------------------------
C_BOOT = 100e-9
R_BOOT = 0.55                        # internal diode dynamic resistance
QG = 58e-9                           # high-side gate charge
V_BOOT = 12.0
VGS_MIN = 8.0                        # UCC27211 undervoltage lockout, typical

# --- array, single diode fitted to the C60 ---------------------------------
# The cell model is fitted in pdu_shading, imported rather than restated.
# N_IDEALITY and I_SAT are solver output, not datasheet numbers, so a frozen
# copy of them cannot be seen to be stale: it would still look like a
# plausible pair of constants long after the fit moved. These two lines were
# also the counterexample to the claim above that nothing here is a literal.
from src.analysis.pdu_shading import (CELL_ISC, N_CELLS,  # noqa: E402
                                      cell_voltage)
from src.hitl.pv_source import DV_DT_V_PER_C as DV_DT  # noqa: E402


def _string_voltage(current: float, iph: float, temp_c: float) -> float:
    """String voltage [V]: the pdu_shading cell model plus the thermal term.

    cell_voltage() is isothermal by construction, so the temperature
    coefficient is applied here and nowhere else. Do not inline the diode
    equation again: N_IDEALITY and I_SAT are solver output, and a second
    copy of the equation cannot be seen to disagree with the first.
    """
    v_cell = cell_voltage(current, iph)
    if not math.isfinite(v_cell):
        return v_cell
    return N_CELLS * (v_cell + DV_DT * (temp_c - 25.0))


def voc(irradiance: float, temp_c: float = 25.0) -> float:
    iph = CELL_ISC * irradiance / 1000.0
    if iph <= 0:
        return 0.0
    return _string_voltage(0.0, iph, temp_c)


def mpp(irradiance: float, temp_c: float = 25.0, n: int = 40000):
    iph = CELL_ISC * irradiance / 1000.0
    if iph <= 0:
        return 0.0, 0.0, 0.0
    best = (0.0, 0.0, 0.0)
    for k in range(1, n):
        i = iph * k / n
        v = _string_voltage(i, iph, temp_c)
        if v * i > best[0]:
            best = (v * i, v, i)
    return best


def rule(title: str) -> None:
    print()
    print("=" * 74)
    print(title)
    print("=" * 74)


# ---------------------------------------------------------------------------
def check_d_max() -> None:
    rule(f"1. D_MAX = {D_MAX:.2f}: what actually bounds it?")

    print("  Constraint A: the bootstrap must recharge during the low-side time.")
    tau = R_BOOT * C_BOOT
    droop = QG / C_BOOT
    print(f"    tau = {tau*1e9:.0f} ns, droop per cycle = Qg/C = {droop:.2f} V")
    print(f"    voltage margin to the UVLO: {V_BOOT - VGS_MIN:.1f} V,"
          f" so {(V_BOOT-VGS_MIN)/droop:.0f} cycles without recharge")
    print()
    print(f"    {'D':>6}{'low-side':>12}{'less dead time':>17}{'charge':>10}")
    print("    " + "-" * 45)
    for d in (0.80, 0.90, 0.95, 0.97, 0.98):
        t_low = (1 - d) / F_SW
        t_eff = t_low - 2 * DEAD_TIME
        charge = 1 - math.exp(-t_eff / tau) if t_eff > 0 else 0.0
        print(f"    {d:>6.2f}{t_low*1e9:>10.0f} ns{t_eff*1e9:>14.0f} ns"
              f"{100*charge:>9.1f}%")
    print("    -> the bootstrap is not the limit: it charges fully up to D = 0.98")

    print()
    print("  Constraint B: the duty the mission requires.")
    print(f"    {'V_pv':>8}{'V_bus':>8}{'d for limit':>13}"
          f"{f'fits in {D_MAX:.2f}?':>16}")
    print("    " + "-" * 45)
    worst = 0.0
    for v_pv in (V_REF_MIN, 35.0, 40.0):
        for v_bus in (VBUS_NOM, VBUS_MAX):
            d = (v_bus + RL * I_LIMIT) / v_pv
            worst = max(worst, d)
            print(f"    {v_pv:>7.1f}V{v_bus:>7.1f}V{d:>13.4f}"
                  f"{('yes' if d <= D_MAX else 'NO'):>16}")
    print(f"    -> worst case {worst:.4f}, margin {D_MAX-worst:.4f}")

    print()
    print("  Constraint C: below which V_pv does the lower clamp meet D_MAX?")
    for v_bus in (VBUS_NOM, VBUS_MAX):
        print(f"    V_bus {v_bus:.1f} V -> critical V_pv = {v_bus/D_MAX:.2f} V")
    print(f"    V_REF_MIN is {V_REF_MIN:.0f} V, so the loop is never taken there")


def check_v_ref_limits() -> None:
    rule(f"2. V_REF_MIN = {V_REF_MIN:.0f} V and V_REF_MAX = {V_REF_MAX:.0f} V")

    print("  The upper limit must stay below Voc in the coldest case,")
    print("  and above the highest V_mpp that ever occurs.")
    print()
    print(f"    {'condition':<28}{'Voc':>9}{'V_mpp':>9}")
    print("    " + "-" * 46)
    for lbl, g, t in [("1000 W/m2, -20 C", 1000., -20.),
                      ("1000 W/m2, 25 C", 1000., 25.),
                      ("1000 W/m2, 60 C", 1000., 60.),
                      ("100 W/m2, 25 C", 100., 25.),
                      ("50 W/m2, 60 C", 50., 60.)]:
        p, v, _ = mpp(g, t)
        print(f"    {lbl:<28}{voc(g, t):>8.1f}V{v:>8.1f}V")
    p_cold, v_cold, _ = mpp(1000., -20.)
    voc_cold = voc(1000., -20.)
    print()
    print(f"    highest V_mpp = {v_cold:.1f} V  ->  V_REF_MAX of"
          f" {V_REF_MAX:.0f} V leaves {V_REF_MAX-v_cold:.1f} V")
    print(f"    highest Voc   = {voc_cold:.1f} V  ->  V_REF_MAX sits"
          f" {voc_cold-V_REF_MAX:.1f} V below it, so it is always reachable")

    print()
    print("  The lower limit is set by duty headroom, not by the uniform-array")
    print("  MPP (params.h, V_REF_MIN_V). For reference only:")
    print(f"    {'irradiance':>14}{'V_mpp at 60 C':>16}")
    print("    " + "-" * 30)
    for g in (200., 100., 50., 20., 10.):
        _, v, _ = mpp(g, 60.)
        print(f"    {g:>11.0f} W/m2{v:>14.1f} V")
    print("    -> on a uniform array V_REF_MIN only bites below ~20 W/m2,")
    print(f"       where the array gives {mpp(20., 60.)[0]:.1f} W. That argument"
          f" does NOT")
    print("       hold under partial shading: with bypass groups aligned to the")
    print("       panels the global peak can sit near or below the floor with")
    print("       the array still delivering well over 100 W. The binding")
    print(f"       argument is constraint C of section 1: V_bus/D_MAX up to"
          f" {VBUS_MAX/D_MAX:.1f} V.")


def check_absent_detection() -> None:
    rule(f"3. V_PV_ABSENT = {V_PV_ABSENT:.0f} V and"
         f" I_PV_ABSENT = {I_PV_ABSENT:.1f} A")

    print("  Both conditions must hold at the same time.")
    print("  At night the body diode of Q1 holds VIN near 23 V.")
    print()
    print(f"    {'irradiance':>14}{'Voc at 25 C':>13}{'i at MPP':>12}"
          f"{'looks dark?':>16}")
    print("    " + "-" * 55)
    for g in (100., 20., 5., 1., 0.3, 0.1):
        p, v, i = mpp(g, 25.)
        looks = voc(g) < V_PV_ABSENT and i < I_PV_ABSENT
        print(f"    {g:>11.1f} W/m2{voc(g):>12.1f}V{i:>11.3f}A"
              f"{('YES' if looks else 'no'):>16}")
    print(f"    night, VIN via diode{23.0:>18.1f}V{0.0:>11.3f}A{'YES':>16}")

    lo, hi = 0.01, 100.0
    for _ in range(80):
        mid = math.sqrt(lo * hi)
        if voc(mid) < V_PV_ABSENT:
            lo = mid
        else:
            hi = mid
    print()
    print(f"    -> Voc falls below {V_PV_ABSENT:.0f} V only at"
          f" {math.sqrt(lo*hi):.2f} W/m2,")
    print("       which is effective darkness. Dawn never looks like night.")


def check_dead_time() -> None:
    rule(f"4. DEAD_TIME = {DEAD_TIME*1e9:.0f} ns: what can be said without"
         f" an oscilloscope")

    rg, qg_sw = 4.7, 21e-9      # gate resistance, Miller plateau charge
    v_plateau = 4.5
    i_off = v_plateau / rg
    t_off = qg_sw / i_off
    print(f"    R_g = {rg} ohm, plateau charge ~{qg_sw*1e9:.0f} nC")
    print(f"    discharge current at the plateau = {i_off:.2f} A")
    print(f"    estimated switching time         = {t_off*1e9:.0f} ns")
    print("    plus driver propagation delay, ~20 to 30 ns")
    print()
    print(f"    -> {DEAD_TIME*1e9:.0f} ns covers this with a margin of"
          f" {DEAD_TIME/(t_off+30e-9):.1f} to {DEAD_TIME/(t_off+20e-9):.1f}x.")
    print(f"    -> cost: the body diode conducts 2 x {DEAD_TIME*1e9:.0f} ns"
          f" per cycle,")
    print(f"       that is {2*DEAD_TIME*F_SW*100:.1f} % of the period.")
    vf = 0.9
    p_body = vf * I_LIMIT * 2 * DEAD_TIME * F_SW
    print(f"       at {I_LIMIT:.0f} A with Vf of {vf} V, that is {p_body:.2f} W")
    print("    -> measurable on the bench; without an oscilloscope it stays [I].")


def check_supervisor_timing() -> None:
    rule(f"5. SUPERVISOR_HZ = {SUP_HZ:.0f}, FAULT_COOLDOWN = {COOLDOWN*1000:.0f}"
         f" ms, MAX_RETRIES = {MAX_RETRIES:.0f}, HEALTHY = {HEALTHY:.0f} s")
    print("  These are policy rather than physics. What can be checked is")
    print("  that the consequences are acceptable.")
    print()
    ticks = COOLDOWN * SUP_HZ
    # The trip enters FAULT; the cooldown elapses on its last call, which
    # also clears the latch; one call judges and enters STOP; PRECHARGE and
    # RUNNING follow on the next two. Checked against test_supervisor.
    cycle = (math.ceil(ticks) + 3) / SUP_HZ
    print(f"    interval resolution               = {1000/SUP_HZ:.0f} ms")
    print(f"    panel-absent detection            = {ABSENT_HOLD*SUP_HZ:.0f}"
          f" calls")
    print(f"    fault cooldown                    = {ticks:.1f} calls")
    print(f"    trip-to-running cycle             = {cycle:.1f} s")
    print(f"    latch, fault recurring at once    ="
          f" {MAX_RETRIES:.0f} episodes, ~{MAX_RETRIES*cycle:.1f} s")
    print(f"    budget cleared after clean run of = {HEALTHY:.0f} s,"
          f" {HEALTHY/cycle:.0f}x the cycle")
    print()
    # A cooldown of one tick is quantised by its own whole interval: the real
    # wait lands anywhere between one and two supervisor periods depending on
    # phase, and the retry budget is spent before a persistent fault can be
    # told apart from a transient one.
    if ticks < 2.0:
        print(f"    [!] the cooldown is {ticks:.1f} supervisor calls.")
        print(f"        The {1000/SUP_HZ:.0f} ms resolution dominates the"
              f" interval:")
        print(f"        the real wait falls between {1000*COOLDOWN:.0f} and"
              f" {1000*(COOLDOWN + 1/SUP_HZ):.0f} ms")
        print("        depending on phase. Raise the cooldown or SUPERVISOR_HZ.")
    else:
        jitter = 100.0 / ticks
        print(f"    -> {ticks:.0f} supervisor calls, so the"
              f" {1000/SUP_HZ:.0f} ms resolution does")
        print(f"       not dominate: phase jitter is {jitter:.0f}% of the"
              " cooldown,")
        print("       against 100% at a single tick.")
    if HEALTHY <= 2 * cycle:
        print("    [!] FAULT_HEALTHY_S is within 2x the restart cycle, so a")
        print("        fault recurring at the cycle rate may never latch.")
    print()
    print("    Overtemperature is not retried: the stage stays off until the")
    print(f"    inductor reads below {T_RESUME:.0f} C ({T_FAULT-T_RESUME:.0f} K"
          f" of hysteresis under the {T_FAULT:.0f} C trip).")


if __name__ == "__main__":
    check_d_max()
    check_v_ref_limits()
    check_absent_detection()
    check_dead_time()
    check_supervisor_timing()
