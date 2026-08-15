"""Cases (a), (b) and (d) of the stimulus matrix in guia_hitl_v4, Part E.

    python -m src.hitl.stimuli            all three
    python -m src.hitl.stimuli manoeuvre  one of them

Each case settles the converter first and only then perturbs it, and the
tracking figure is taken over the disturbance rather than over the run. A
figure that includes the cold start measures the walk down from open circuit,
which case (e) already answered and which would swamp everything here.

Cases (c), (f), (g) and (h) are not here. (f) and (g) need a discharged
battery, because at 24 V the array cannot reach the 14 A limit anywhere in
the envelope: 324 W at -20 degC is 13.5 A. (c) needs the shading model in the
plant. (h) needs firmware that does not exist, and in the HITL it is largely
redundant anyway, since the model knows the true peak and run_hitl already
logs the ratio to it; the duty sweep earns its place on the bench, where the
curve is unknown.

What is being measured, and why it can only be measured here. Tracking
efficiency under a moving irradiance is a property of the algorithm and the
system together. The energy model assumes a number, no datasheet states one,
the bench cannot reproduce transients without a programmable array simulator,
and P&O is a discrete algorithm with history, so it does not fall out of an
analysis either.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Callable

from src.hitl.run_hitl import (FRAMES_PER_SECOND, MPPT_EVERY, Sample,
                               frames_to_reach_peak, run, tracking_efficiency,
                               write_csv)
from src.hitl.pv_source import PvArray

from pathlib import Path

# Rates are quoted in the guide per MPPT period, which is 10 ms or one
# hundred frames. Converting once here keeps the scenarios readable.
MANOEUVRE_RATE = 0.0026   # 30 deg/s, as a fraction per MPPT period
CLOUD_RATE = 0.05         # cloud edge, as a fraction per MPPT period


def _per_frame(rate_per_mppt: float) -> float:
    """A compounding rate quoted per MPPT period, as a per-frame factor."""
    return (1.0 - rate_per_mppt) ** (1.0 / MPPT_EVERY)


@dataclass
class Case:
    key: str
    title: str
    irradiance: float
    temperature: float
    ambient: float
    settle_frames: int
    disturb_frames: int
    tail_frames: int
    scenario: Callable
    expectation: str

    @property
    def frames(self) -> int:
        return self.settle_frames + self.disturb_frames + self.tail_frames


def settle_frames_for(irradiance: float, temperature: float) -> int:
    """Enough frames to be at the peak before anything is perturbed.

    frames_to_reach_peak is an upper bound on the walk down from the seed;
    the stage is off for the first supervisor call on top of that, and this
    doubles the total so the converter is not merely at the peak but has been
    there a while.
    """
    probe = PvArray(irradiance=irradiance, temperature_c=temperature)
    return 2 * (1000 + frames_to_reach_peak(probe))


def make_ramp(rate_per_mppt: float, nominal: float, floor_fraction: float,
              settle: int, down_frames: int, hold_frames: int,
              up_frames: int) -> Callable:
    """Down at a fixed compounding rate, hold, and back up the same way.

    Both cases in the guide are quoted as a percentage per MPPT period, so a
    compounding ramp is the literal reading. A manoeuvre would really follow
    the cosine of an incidence angle and a cloud edge would not be smooth at
    all; what is being tested is whether the tracker keeps up with a rate,
    and the rate is what the criterion names.
    """
    down_factor = _per_frame(rate_per_mppt)
    up_factor = 1.0 / down_factor
    floor = nominal * floor_fraction

    def scenario(n: int, array: PvArray, plant) -> None:
        if n < settle:
            array.irradiance = nominal
        elif n < settle + down_frames:
            array.irradiance = max(floor, array.irradiance * down_factor)
        elif n < settle + down_frames + hold_frames:
            pass
        elif n < settle + down_frames + hold_frames + up_frames:
            array.irradiance = min(nominal, array.irradiance * up_factor)
        else:
            array.irradiance = nominal

    return scenario


def build_cases() -> list[Case]:
    cases: list[Case] = []

    # ---- (a) manoeuvre ---------------------------------------------------
    settle = settle_frames_for(1000.0, 25.0)
    down = up = 10_000          # one second each way
    cases.append(Case(
        key="manoeuvre",
        title="(a) manoeuvre at 30 deg/s, 0.26 per cent per 10 ms",
        irradiance=1000.0, temperature=25.0, ambient=25.0,
        settle_frames=settle, disturb_frames=down + up, tail_frames=5_000,
        scenario=make_ramp(MANOEUVRE_RATE, 1000.0, 0.60,
                           settle, down, 0, up),
        expectation="guide criterion: about 99.7 per cent, 98 at worst",
    ))

    # ---- (b) cloud edge --------------------------------------------------
    # 5 per cent per MPPT period from 1000 down to 150 W/m2 takes about
    # thirty-seven periods, so 4000 frames covers it with room to spare.
    settle = settle_frames_for(1000.0, 25.0)
    down = up = 4_000
    hold = 5_000
    cases.append(Case(
        key="cloud",
        title="(b) cloud edge, 5 per cent per 10 ms",
        irradiance=1000.0, temperature=25.0, ambient=25.0,
        settle_frames=settle, disturb_frames=down + hold + up,
        tail_frames=5_000,
        scenario=make_ramp(CLOUD_RATE, 1000.0, 0.15,
                           settle, down, hold, up),
        expectation=("guide criterion: about 96.7 per cent with "
                     "re-anchoring, 93.1 without. The firmware has no "
                     "re-anchoring, so the second figure is the applicable "
                     "one"),
    ))

    # ---- (d) low irradiance ----------------------------------------------
    # 100 W/m2 at 60 degC puts the peak at 36.5 V, inside the 35 to 38 V the
    # guide names. The same manoeuvre is applied as in (a) on purpose: the
    # difference between the two figures is the effect the case is asking
    # about, since the voltage loop settles in 20.8 ms near Isc against an
    # MPPT period of 10.
    settle = settle_frames_for(100.0, 60.0)
    down = up = 10_000
    cases.append(Case(
        key="low",
        title="(d) low irradiance, the same manoeuvre at 100 W/m2 and 60 degC",
        irradiance=100.0, temperature=60.0, ambient=40.0,
        settle_frames=settle, disturb_frames=down + up, tail_frames=5_000,
        scenario=make_ramp(MANOEUVRE_RATE, 100.0, 0.60,
                           settle, down, 0, up),
        expectation=("no numeric criterion in the guide. The question is "
                     "how far this falls below case (a)"),
    ))

    # ---- (d2) low irradiance, harsh ---------------------------------------
    # Case (d) above showed no degradation, and the stimulus is why: a fixed
    # fraction of irradiance is ten times weaker in absolute terms at 100
    # W/m2 than at 1000. The cloud rate is twenty times faster, so if the
    # slow voltage loop at low irradiance costs anything, it shows here or
    # it does not exist. Reported alongside case (b), which is the same
    # stimulus at full sun.
    settle = settle_frames_for(100.0, 60.0)
    down = up = 4_000
    hold = 5_000
    cases.append(Case(
        key="low_harsh",
        title="(d2) low irradiance under the cloud-edge rate",
        irradiance=100.0, temperature=60.0, ambient=40.0,
        settle_frames=settle, disturb_frames=down + hold + up,
        tail_frames=5_000,
        scenario=make_ramp(CLOUD_RATE, 100.0, 0.15,
                           settle, down, hold, up),
        expectation=("compare against case (b), which is this stimulus at "
                     "1000 W/m2"),
    ))

    return cases


def report(case: Case, log: list[Sample]) -> dict[str, float]:
    settled = log[:case.settle_frames]
    disturbed = log[case.settle_frames:case.settle_frames + case.disturb_frames]

    eta_settled = 100.0 * tracking_efficiency(
        settled, skip=max(0, len(settled) - 5_000))
    eta_disturbed = 100.0 * tracking_efficiency(disturbed)

    worst = min((s.p_array_w / s.p_available_w
                 for s in disturbed if s.p_available_w > 0.0), default=0.0)

    print(f"\n{case.title}")
    print(f"  {case.expectation}")
    print()
    print(f"  irradiance        {min(s.irradiance for s in log):.0f} to "
          f"{max(s.irradiance for s in log):.0f} W/m2")
    print(f"  eta before        {eta_settled:.2f}%  "
          f"(last 5000 settled frames)")
    print(f"  eta under stimulus {eta_disturbed:.2f}%  "
          f"({len(disturbed)} frames, "
          f"{len(disturbed) / FRAMES_PER_SECOND:.2f} s)")
    print(f"  worst instant     {100.0 * worst:.2f}% of available")
    print(f"  peak i_L          {max(s.i_l_true for s in log):.2f} A")
    print(f"  T_ind final       {log[-1].t_ind_c:.1f} C")

    reversed_frames = [s for s in log if s.i_l_true < -0.01]
    if reversed_frames:
        print(f"  [!] inductor current negative on {len(reversed_frames)} "
              f"frames: outside the region the plant models")

    flags = sorted({f for s in log for f in s.flags.split("|") if f})
    print(f"  flags seen        {', '.join(flags)}")

    return {"settled": eta_settled, "disturbed": eta_disturbed,
            "worst": 100.0 * worst}


def main() -> int:
    wanted = sys.argv[1:] or None
    cases = [c for c in build_cases()
             if wanted is None or c.key in wanted]
    if not cases:
        raise SystemExit(f"no such case. Available: "
                         f"{[c.key for c in build_cases()]}")

    results = {}
    for case in cases:
        print(f"\n{'=' * 70}")
        print(f"{case.title}")
        print(f"{'=' * 70}")
        print(f"  {case.frames} frames "
              f"({case.frames / FRAMES_PER_SECOND:.2f} s), "
              f"settling for the first {case.settle_frames}")
        log = run(case.frames, case.irradiance, case.temperature,
                  case.ambient, scenario=case.scenario, progress=False)
        results[case.key] = report(case, log)
        write_csv(log, Path(f"logs/stimulus_{case.key}.csv"))

    if len(results) > 1:
        print(f"\n{'=' * 70}")
        print("  case          settled     under stimulus    worst instant")
        for key, r in results.items():
            print(f"  {key:<12}{r['settled']:>8.2f}%{r['disturbed']:>16.2f}%"
                  f"{r['worst']:>16.2f}%")
        if "manoeuvre" in results and "low" in results:
            drop = (results["manoeuvre"]["disturbed"]
                    - results["low"]["disturbed"])
            print(f"\n  Case (d) costs {drop:.2f} points against case (a) "
                  f"under the same stimulus.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
