"""Level 1 thermal envelope for the buck inductor (calculated, no bench).

Purpose
    Turn a handful of inductor datasheet / REDEXPERT figures into the Level 1
    safe-operating envelope P_max(T_amb): the harvest power ceiling implied by
    the thermal limit of the inductor, computed from copper and core losses and
    the thermal resistance to ambient. This is the FIRST numeric envelope of the
    project, available as soon as the part is chosen, before any bench work.

Method
    The inductor is the envelope-fixing component (handoff: not the MOSFET). Its
    steady-state hot-spot temperature is

        T_hot(I) = T_amb + Rth_ha * P_loss(I) + dT_hotspot

    where
        P_loss(I) = I**2 * DCR        (copper, DC winding loss)
                    + P_core          (core + AC winding loss, ~current-weak,
                                        taken at the operating point)
        Rth_ha    = thermal resistance hot-path to ambient [K/W]
        dT_hotspot= winding hot-spot above the surface where Rth is referenced
                    (handoff: 5-15 C); an explicit margin, not a fudge.

    The thermal current limit I_thermal(T_amb) is the largest current for which
    T_hot(I) <= T_max. Solving the quadratic in I:

        I_thermal = sqrt( ( (T_max - T_amb)/Rth_ha - dT_hotspot/Rth_ha
                            - P_core ) / DCR )

    The envelope in power terms, referred to the harvest node used by the v1
    cap-check (bus side, output of the buck), is

        P_max(T_amb) = V_bus * I_thermal(T_amb) * eta_conv

    with eta_conv an optional conduction-loss derate; default 1.0 (the cap-check
    node is already the delivered harvest, so leave 1.0 unless you deliberately
    fold converter loss in here).

Scope and honesty
    - Level 1 is a conservative CALCULATED floor. Confidence is high in the
      method, moderate in the numbers, which are only as good as the datasheet
      DCR / P_core / Rth. The reportable envelope is Level 1.5 (thermistor +
      measured Rth + hot-spot margin), never this.
    - P_core is treated as a single operating-point value (from REDEXPERT at the
      target ripple / frequency / duty). It is weakly current-dependent through
      ripple; a fixed value is the standard Level 1 simplification and is
      conservative if taken at the peak-ripple operating point.
    - I_sat(hot) is NOT modelled here. Saturation is a separate gate on the part
      choice (handoff): verify peak inductor current against I_sat at T_max in
      REDEXPERT before ordering. This sheet assumes the part is not saturating.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass


@dataclass
class Inductor:
    """Datasheet / REDEXPERT figures for one candidate."""
    name: str
    L_uH: float          # inductance [uH]
    DCR_mohm: float      # DC winding resistance [mohm]
    P_core_W: float      # core + AC winding loss at the operating point [W]
    Rth_ha_KW: float     # thermal resistance hot-path to ambient [K/W]
    Isat_hot_A: float    # saturation current at T_max [A] (gate, not modelled)


def i_thermal(
    ind: Inductor,
    t_amb_C: float,
    t_max_C: float,
    dt_hotspot_C: float,
) -> float | None:
    """Largest DC current with T_hot(I) <= t_max_C, or None if the operating
    point is already over temperature at zero current."""
    dcr = ind.DCR_mohm * 1e-3
    budget = (t_max_C - t_amb_C) / ind.Rth_ha_KW - dt_hotspot_C / ind.Rth_ha_KW \
        - ind.P_core_W
    if budget <= 0.0:
        return None  # no thermal headroom even at I=0 (core loss alone exceeds)
    return math.sqrt(budget / dcr)


def p_max(
    ind: Inductor,
    t_amb_C: float,
    t_max_C: float,
    dt_hotspot_C: float,
    v_bus_V: float,
    eta_conv: float = 1.0,
) -> float | None:
    """Level 1 harvest-power ceiling [W] at the cap-check node."""
    i_lim = i_thermal(ind, t_amb_C, t_max_C, dt_hotspot_C)
    if i_lim is None:
        return None
    return v_bus_V * i_lim * eta_conv


def envelope_table(
    ind: Inductor,
    t_amb_list: list[float],
    t_max_C: float,
    dt_hotspot_C: float,
    v_bus_V: float,
    eta_conv: float,
    i_peak_A: float,
) -> None:
    """Print I_thermal and P_max across ambient temperatures, plus the sat gate."""
    print(f"=== LEVEL 1 ENVELOPE  ({ind.name}) ===")
    print(f"L={ind.L_uH:g} uH  DCR={ind.DCR_mohm:g} mohm  "
          f"P_core={ind.P_core_W:g} W  Rth={ind.Rth_ha_KW:g} K/W  "
          f"Isat(hot)={ind.Isat_hot_A:g} A")
    print(f"T_max={t_max_C:g} C  dT_hotspot={dt_hotspot_C:g} C  "
          f"V_bus={v_bus_V:g} V  eta_conv={eta_conv:g}")
    print("-" * 52)
    print(f"{'T_amb [C]':>10}{'I_thermal [A]':>16}{'P_max [W]':>14}")
    print("-" * 52)
    for t in t_amb_list:
        i_lim = i_thermal(ind, t, t_max_C, dt_hotspot_C)
        if i_lim is None:
            print(f"{t:>10.0f}{'--':>16}{'core loss > budget':>26}")
            continue
        pm = v_bus_V * i_lim * eta_conv
        print(f"{t:>10.0f}{i_lim:>16.2f}{pm:>14.1f}")
    print("-" * 52)

    # Saturation gate (handoff): peak inductor current vs Isat at T_max.
    sat_margin = ind.Isat_hot_A - i_peak_A
    verdict = "OK" if sat_margin > 0 else "FAIL: peak exceeds Isat(hot)"
    print(f"sat gate: I_peak={i_peak_A:g} A vs Isat(hot)={ind.Isat_hot_A:g} A"
          f"  -> margin {sat_margin:+.1f} A  [{verdict}]")
    print()
    print("NOTE: Level 1 is a calculated floor. The reportable envelope is "
          "Level 1.5 (measured Rth + hot-spot margin). I_sat is a part-choice "
          "gate, verify in REDEXPERT at T_max before ordering.")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Level 1 thermal envelope P_max(T_amb) for the buck inductor."
    )
    # Inductor figures (from datasheet / REDEXPERT). Defaults are PLACEHOLDERS
    # in the handoff's provisional range; replace with the chosen part.
    ap.add_argument("--name", default="candidate")
    ap.add_argument("--L-uH", type=float, default=68.0)
    ap.add_argument("--DCR-mohm", type=float, default=25.0,
                    help="DC winding resistance [mohm].")
    ap.add_argument("--P-core-W", type=float, default=0.6,
                    help="Core + AC winding loss at operating point [W] (REDEXPERT).")
    ap.add_argument("--Rth-KW", type=float, default=20.0,
                    help="Thermal resistance hot-path to ambient [K/W].")
    ap.add_argument("--Isat-hot-A", type=float, default=16.0,
                    help="Saturation current at T_max [A].")
    # Thermal / operating parameters.
    ap.add_argument("--t-max-C", type=float, default=100.0,
                    help="Inductor temperature limit [C] (provisional; core-driven).")
    ap.add_argument("--dt-hotspot-C", type=float, default=10.0,
                    help="Winding hot-spot above surface [C] (handoff: 5-15).")
    ap.add_argument("--v-bus-V", type=float, default=24.0)
    ap.add_argument("--eta-conv", type=float, default=1.0)
    ap.add_argument("--i-peak-A", type=float, default=13.0,
                    help="Peak inductor current for the saturation gate [A].")
    ap.add_argument("--t-amb", type=float, nargs="+",
                    default=[25.0, 40.0, 55.0, 70.0],
                    help="Ambient temperatures to tabulate [C].")
    args = ap.parse_args()

    ind = Inductor(
        name=args.name, L_uH=args.L_uH, DCR_mohm=args.DCR_mohm,
        P_core_W=args.P_core_W, Rth_ha_KW=args.Rth_KW, Isat_hot_A=args.Isat_hot_A,
    )
    envelope_table(
        ind, args.t_amb, args.t_max_C, args.dt_hotspot_C,
        args.v_bus_V, args.eta_conv, args.i_peak_A,
    )


if __name__ == "__main__":
    main()
