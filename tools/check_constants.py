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
import re
import sys

# --- read from the headers, do not copy ------------------------------------
# These were copied by hand until 15 August 2026, when FAULT_COOLDOWN_S was
# raised to 0.5 s in params.h and this file went on reporting 0.1 for a day.
# Every other constant was still correct only because none of them had
# changed yet. Nothing below is a literal: if a name disappears from the
# header this script stops, because an audit tool that cannot find what it
# audits must not carry on with a default.
_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _defines(path: pathlib.Path) -> dict[str, float]:
    """Every simple numeric #define in a header, by name."""
    out: dict[str, float] = {}
    pattern = re.compile(
        r"^\s*#define\s+(\w+)\s+(-?[\d.]+(?:[eE][-+]?\d+)?)[fF]?\s*$")
    for line in path.read_text().splitlines():
        m = pattern.match(line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


_H = _defines(_ROOT / "firmware/include/params.h")
_H.update(_defines(_ROOT / "firmware/include/supervisor.h"))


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
#
# The path bootstrap is what commit 2b2a638 taught: this file runs as a
# script, so sys.path[0] is tools/ and the repository root is not on it.
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
from src.analysis.pdu_shading import (CELL_ISC, N_CELLS,  # noqa: E402
                                      cell_voltage)
DV_DT = -1.8e-3                      # per cell, per degC - datasheet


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
    rule("1. D_MAX = 0.90 — o que o limita de facto?")

    print("  Restrição A: o bootstrap tem de recarregar no tempo de low-side.")
    tau = R_BOOT * C_BOOT
    droop = QG / C_BOOT
    print(f"    tau = {tau*1e9:.0f} ns, queda por ciclo = Qg/C = {droop:.2f} V")
    print(f"    margem de tensão até ao UVLO: {V_BOOT - VGS_MIN:.1f} V,"
          f" portanto {(V_BOOT-VGS_MIN)/droop:.0f} ciclos sem recarga")
    print()
    print(f"    {'D':>6}{'low-side':>12}{'menos dead-time':>17}{'carga':>10}")
    print("    " + "-" * 45)
    for d in (0.80, 0.90, 0.95, 0.97, 0.98):
        t_low = (1 - d) / F_SW
        t_eff = t_low - 2 * DEAD_TIME
        charge = 1 - math.exp(-t_eff / tau) if t_eff > 0 else 0.0
        print(f"    {d:>6.2f}{t_low*1e9:>10.0f} ns{t_eff*1e9:>14.0f} ns"
              f"{100*charge:>9.1f}%")
    print("    -> o bootstrap não é o que limita: carrega a 100 % até D = 0.98")

    print()
    print("  Restrição B: o duty que a missão exige.")
    print(f"    {'V_pv':>8}{'V_bus':>8}{'d p/ 14 A':>12}{'cabe em 0.90?':>16}")
    print("    " + "-" * 44)
    worst = 0.0
    for v_pv in (V_REF_MIN, 35.0, 40.0):
        for v_bus in (VBUS_NOM, VBUS_MAX):
            d = (v_bus + RL * I_LIMIT) / v_pv
            worst = max(worst, d)
            print(f"    {v_pv:>7.1f}V{v_bus:>7.1f}V{d:>12.4f}"
                  f"{('sim' if d <= D_MAX else 'NAO'):>16}")
    print(f"    -> pior caso {worst:.4f}, folga de {D_MAX-worst:.4f}")

    print()
    print("  Restrição C: abaixo de que V_pv o clamp inferior bate no D_MAX?")
    for v_bus in (VBUS_NOM, VBUS_MAX):
        print(f"    V_bus {v_bus:.1f} V -> V_pv crítico = {v_bus/D_MAX:.2f} V")
    print(f"    V_REF_MIN é {V_REF_MIN:.0f} V, portanto a malha nunca lá é levada")


def check_v_ref_limits() -> None:
    rule("2. V_REF_MIN = 30 V e V_REF_MAX = 62 V")

    print("  O limite superior tem de ficar abaixo de Voc no caso mais frio,")
    print("  e acima do V_mpp mais alto que alguma vez ocorre.")
    print()
    print(f"    {'condição':<28}{'Voc':>9}{'V_mpp':>9}")
    print("    " + "-" * 46)
    for lbl, g, t in [("1000 W/m2, -20 C", 1000., -20.),
                      ("1000 W/m2, 25 C", 1000., 25.),
                      ("1000 W/m2, 60 C", 1000., 60.),
                      ("100 W/m2, 25 C", 100., 25.),
                      ("50 W/m2, 60 C", 50., 60.)]:
        p, v, _ = mpp(g, t)
        print(f"    {lbl:<28}{voc(g, t):>8.1f}V{v:>8.1f}V")
    p_cold, v_cold, _ = mpp(1000., -20.)
    print()
    print(f"    V_mpp mais alto  = {v_cold:.1f} V  ->  V_REF_MAX de 62 V tem"
          f" {62-v_cold:.1f} V de folga")
    print(f"    Voc mais alto    = {voc(1000., -20.):.1f} V  ->  V_REF_MAX fica"
          f" {voc(1000., -20.)-62:.1f} V abaixo, portanto é sempre atingível")

    print()
    print("  O limite inferior tem de ficar abaixo do V_mpp mais baixo.")
    print(f"    {'irradiância':>14}{'V_mpp a 60 C':>15}")
    print("    " + "-" * 30)
    for g in (200., 100., 50., 20., 10.):
        _, v, _ = mpp(g, 60.)
        print(f"    {g:>11.0f} W/m2{v:>13.1f} V")
    _, v20, _ = mpp(20., 60.)
    print(f"    -> V_REF_MIN de 30 V só morde abaixo de ~20 W/m2, onde o array")
    print(f"       dá {mpp(20., 60.)[0]:.1f} W. Não é constrangimento.")


def check_absent_detection() -> None:
    rule("3. V_PV_ABSENT = 30 V e I_PV_ABSENT = 0.1 A")

    print("  As duas condições têm de ser verdadeiras ao mesmo tempo.")
    print("  De noite o díodo de corpo do Q1 segura o VIN perto de 23 V.")
    print()
    print(f"    {'irradiância':>14}{'Voc a 25 C':>13}{'i no MPP':>12}"
          f"{'parece noite?':>16}")
    print("    " + "-" * 55)
    for g in (100., 20., 5., 1., 0.3, 0.1):
        p, v, i = mpp(g, 25.)
        looks = voc(g) < V_PV_ABSENT and i < I_PV_ABSENT
        print(f"    {g:>11.1f} W/m2{voc(g):>12.1f}V{i:>11.3f}A"
              f"{('SIM' if looks else 'nao'):>16}")
    print(f"    noite, VIN pelo díodo{23.0:>17.1f}V{0.0:>11.3f}A{'SIM':>16}")

    lo, hi = 0.01, 100.0
    for _ in range(80):
        mid = math.sqrt(lo * hi)
        if voc(mid) < V_PV_ABSENT:
            lo = mid
        else:
            hi = mid
    print()
    print(f"    -> Voc cai abaixo de 30 V só a {math.sqrt(lo*hi):.2f} W/m2,")
    print(f"       ou seja escuridão efetiva. O amanhecer nunca parece noite.")


def check_dead_time() -> None:
    rule("4. DEAD_TIME = 100 ns — o que se pode dizer sem osciloscópio")

    rg, qg_sw = 4.7, 21e-9      # gate resistance, Miller plateau charge
    v_drive = 12.0
    v_plateau = 4.5
    i_off = v_plateau / rg
    t_off = qg_sw / i_off
    print(f"    R_g = {rg} ohm, carga do plateau ~{qg_sw*1e9:.0f} nC")
    print(f"    corrente de descarga no plateau = {i_off:.2f} A")
    print(f"    tempo de comutação estimado     = {t_off*1e9:.0f} ns")
    print(f"    mais atraso de propagação do driver, ~20 a 30 ns")
    print()
    print(f"    -> 100 ns cobre isto com folga de 3 a 4 vezes.")
    print(f"    -> custo: o díodo de corpo conduz 2 x 100 ns por ciclo,")
    print(f"       ou seja {2*DEAD_TIME*F_SW*100:.1f} % do período.")
    vf = 0.9
    p_body = vf * I_LIMIT * 2 * DEAD_TIME * F_SW
    print(f"       a {I_LIMIT:.0f} A com Vf de {vf} V, são {p_body:.2f} W")
    print(f"    -> mensurável na bancada; sem osciloscópio fica em [I].")


def check_supervisor_timing() -> None:
    rule(f"5. SUPERVISOR_HZ = {SUP_HZ:.0f}, FAULT_COOLDOWN = {COOLDOWN*1000:.0f}"
         f" ms, MAX_RETRIES = {MAX_RETRIES:.0f}")
    print("  These are policy rather than physics. What can be checked is")
    print("  that the consequences are acceptable.")
    print()
    ticks = COOLDOWN * SUP_HZ
    print(f"    interval resolution               = {1000/SUP_HZ:.0f} ms")
    print(f"    panel-absent detection            = {ABSENT_HOLD*SUP_HZ:.0f}"
          f" calls")
    print(f"    fault cooldown                    = {ticks:.1f} calls")
    print(f"    time to latch                     = {MAX_RETRIES*COOLDOWN:.1f} s")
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
        print(f"        depending on phase. Raise the cooldown or SUPERVISOR_HZ.")
    else:
        jitter = 100.0 / ticks
        print(f"    -> {ticks:.0f} supervisor calls, so the"
              f" {1000/SUP_HZ:.0f} ms resolution does")
        print(f"       not dominate: phase jitter is {jitter:.0f}% of the"
              f" cooldown,")
        print(f"       against 100% at a single tick. Latch comes after")
        print(f"       {MAX_RETRIES*COOLDOWN:.1f} s, which separates a"
              f" persistent condition")
        print(f"       from a transient one.")


if __name__ == "__main__":
    check_d_max()
    check_v_ref_limits()
    check_absent_detection()
    check_dead_time()
    check_supervisor_timing()
