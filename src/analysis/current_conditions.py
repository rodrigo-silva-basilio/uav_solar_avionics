"""Check the buck current limits before the schematic review.

Two conditions from the handoff, and they do not live on the same current:

  enforcement (thermal, AVERAGE current):   i_op_avg <= i_lim <= i_thermal(T_amb)
  protection  (instantaneous PEAK current): i_op_peak < i_trip < i_sat_hot

i_thermal comes from the I^2*DCR heating balance, so it is an average/RMS
current and is compared against averages. The trip and saturation are
instantaneous events, compared against the peak. Mixing them looks fine and is
wrong.

The FDIR trip is fault protection only. If it sat at or below the operating
peak it would fire on normal harvest, so we also require the peak drawn at the
loop limit (i_lim + ripple/2) to stay under i_trip.

Everything here is Level 1 (calculated i_thermal). The whole enforcement side
hinges on t_amb_hot, which is the still-open thermal boundary condition
(OAT at altitude + bay delta + low-density convection penalty). Sweep it.
"""

from __future__ import annotations

import argparse

from src.analysis.inductor_envelope import Inductor, i_thermal


def max_ambient_at(ind: Inductor, i_target: float, t_max: float,
                   dt_hotspot: float, lo: float = -40.0, hi: float = 150.0) -> float | None:
    """Hottest T_amb at which i_thermal still reaches i_target.

    i_thermal is monotone decreasing in T_amb, so bisect on the crossing.
    Returns None if even the cold end cannot reach i_target.
    """
    def reaches(t: float) -> bool:
        v = i_thermal(ind, t, t_max, dt_hotspot)
        return v is not None and v >= i_target

    if not reaches(lo):
        return None
    if reaches(hi):
        return hi
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if reaches(mid):
            lo = mid
        else:
            hi = mid
    return lo


def check(ind: Inductor, *, i_op_avg: float, i_op_peak: float, ripple_pp: float,
          i_lim: float, i_trip: float, i_sat_hot: float, t_amb_hot: float,
          t_max: float, dt_hotspot: float, t_amb_list: list[float]) -> None:
    i_ceiling = i_thermal(ind, t_amb_hot, t_max, dt_hotspot)  # enforcement ceiling
    i_lim_peak = i_lim + 0.5 * ripple_pp                       # peak drawn at the limit

    print(f"=== CURRENT CONDITIONS  ({ind.name}) ===")
    print(f"i_op_avg={i_op_avg:g}  i_op_peak={i_op_peak:g}  ripple_pp={ripple_pp:g} A")
    print(f"i_lim={i_lim:g} (peak at limit {i_lim_peak:g})  i_trip={i_trip:g}  "
          f"i_sat_hot={i_sat_hot:g} A")
    print(f"t_amb_hot={t_amb_hot:g} C  ->  i_thermal(hot)="
          f"{'n/a' if i_ceiling is None else f'{i_ceiling:.2f}'} A")
    print("-" * 60)

    # --- Condition A: enforcement (averages) ---
    a_op = i_op_avg <= i_lim
    a_ceil = (i_ceiling is not None) and (i_lim <= i_ceiling)
    a_ok = a_op and a_ceil
    t_break = max_ambient_at(ind, i_lim, t_max, dt_hotspot)
    print("A. enforcement  i_op_avg <= i_lim <= i_thermal(T_amb)")
    print(f"   i_op_avg <= i_lim : {i_op_avg:g} <= {i_lim:g}  "
          f"[{'ok' if a_op else 'FAIL: limit clips normal harvest'}]")
    ceil_txt = 'n/a' if i_ceiling is None else f'{i_ceiling:.2f}'
    print(f"   i_lim <= ceiling  : {i_lim:g} <= {ceil_txt}  "
          f"[{'ok' if a_ceil else 'FAIL: limit above thermal at hot ambient'}]")
    if t_break is not None:
        print(f"   holds up to T_amb = {t_break:.1f} C  "
              f"(margin {t_break - t_amb_hot:+.1f} C over t_amb_hot)")
    else:
        print("   i_lim never reachable thermally (core loss dominates)")

    # --- Condition B: protection window (peaks) ---
    b_lo = i_op_peak < i_trip
    b_hi = i_trip < i_sat_hot
    b_couple = i_lim_peak < i_trip   # trip must not fire at the limited peak
    b_ok = b_lo and b_hi and b_couple
    print("B. protection   i_op_peak < i_trip < i_sat_hot")
    print(f"   i_op_peak < i_trip : {i_op_peak:g} < {i_trip:g}  "
          f"[{'ok' if b_lo else 'FAIL: trip below operating peak'}]")
    print(f"   i_trip < i_sat_hot : {i_trip:g} < {i_sat_hot:g}  "
          f"[{'ok' if b_hi else 'FAIL: trip above hot saturation'}]")
    print(f"   limit-peak < trip  : {i_lim_peak:g} < {i_trip:g}  "
          f"[{'ok' if b_couple else 'FAIL: trip fires during limited operation'}]")
    print("-" * 60)

    # thermal margin across the mission ambient range
    print(f"{'T_amb [C]':>10}{'i_thermal [A]':>16}{'i_lim ok?':>12}")
    for t in t_amb_list:
        v = i_thermal(ind, t, t_max, dt_hotspot)
        if v is None:
            print(f"{t:>10.0f}{'--':>16}{'--':>12}")
        else:
            print(f"{t:>10.0f}{v:>16.2f}{('yes' if i_lim <= v else 'NO'):>12}")
    print("-" * 60)

    verdict = "PASS" if (a_ok and b_ok) else "FAIL"
    print(f"VERDICT: {verdict}   (A {'ok' if a_ok else 'fail'}, "
          f"B {'ok' if b_ok else 'fail'})")
    if verdict == "PASS":
        print("Both conditions hold at the assumed hot ambient. The envelope does "
              "not shape viability here; the FDIR window is clean.")
    print("Caveat: t_amb_hot is the open thermal boundary condition. If the real "
          "worst-case bay ambient exceeds the A breakpoint above, i_lim must drop "
          "below the operating point and the envelope starts to bite.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Verify the two buck current conditions.")
    # part (WE-HCFT 7443783533470 defaults, corrected P_core = P_AC only)
    ap.add_argument("--DCR-mohm", type=float, default=11.8)
    ap.add_argument("--P-core-W", type=float, default=1.28)  # P_AC, not P_tot
    ap.add_argument("--Rth-KW", type=float, default=8.6)
    ap.add_argument("--Isat-hot-A", type=float, default=32.3)
    ap.add_argument("--t-max-C", type=float, default=100.0)
    ap.add_argument("--dt-hotspot-C", type=float, default=10.0)
    # operating currents
    ap.add_argument("--i-op-avg", type=float, default=11.0)
    ap.add_argument("--i-op-peak", type=float, default=13.0)
    ap.add_argument("--ripple-pp", type=float, default=2.2)
    # design choices under test
    ap.add_argument("--i-lim", type=float, default=14.0)
    ap.add_argument("--i-trip", type=float, default=22.0)
    ap.add_argument("--t-amb-hot", type=float, default=55.0)
    ap.add_argument("--t-amb", type=float, nargs="+",
                    default=[25.0, 40.0, 55.0, 70.0])
    args = ap.parse_args()

    ind = Inductor(name="WE-HCFT-7443783533470", L_uH=47.0, DCR_mohm=args.DCR_mohm,
                   P_core_W=args.P_core_W, Rth_ha_KW=args.Rth_KW,
                   Isat_hot_A=args.Isat_hot_A)
    check(ind, i_op_avg=args.i_op_avg, i_op_peak=args.i_op_peak,
          ripple_pp=args.ripple_pp, i_lim=args.i_lim, i_trip=args.i_trip,
          i_sat_hot=args.Isat_hot_A, t_amb_hot=args.t_amb_hot,
          t_max=args.t_max_C, dt_hotspot=args.dt_hotspot_C, t_amb_list=args.t_amb)


if __name__ == "__main__":
    main()
