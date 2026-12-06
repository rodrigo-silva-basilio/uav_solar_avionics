"""HITL stimulus matrix (report, chapter 7).

    python -m src.hitl.stimuli            every case
    python -m src.hitl.stimuli manoeuvre  one of them, by key

Cases: (a) manoeuvre, (b) cloud edge, (c) partial shading in six variants,
(d) to (d3) low irradiance, (f) and (g) the current limit, and (i) the fault
policy end to end. (f) and (g) run at a 20 V bus because at 24 V the array
cannot reach 14 A anywhere in the envelope.

Not here: (e) panel-absent detection, which the averaged plant cannot
reproduce (see hitl_plant._derivatives), and (h) the duty sweep, which only
makes sense on the bench where the true peak is unknown.

Each case settles first and then applies the disturbance. Tracking
efficiency is taken over the disturbance only and leaves out the walk down
from open circuit at start-up.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Callable

from src.hitl.run_hitl import (FRAMES_PER_SECOND, MPPT_EVERY,
                               V_REF_MIN_V, Sample,
                               frames_to_reach_peak, run, tracking_efficiency,
                               write_csv)
from src.hitl.hitl_plant import I_TRIP_A
from src.hitl.pv_source import PvArray
from src.hitl.shaded_pv_source import ShadedPvArray
from src.analysis.pdu_shading import cell_irradiance
import numpy as np

from pathlib import Path

# Irradiance rates of change, as a compounding fraction per MPPT period
# (10 ms, one hundred frames).
MANOEUVRE_RATE = 0.0026   # 30 deg/s
CLOUD_RATE = 0.05         # cloud edge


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
    v_batt: float = 24.0
    reporter: str = "tracking"
    array_factory: Callable | None = None

    @property
    def frames(self) -> int:
        return self.settle_frames + self.disturb_frames + self.tail_frames


def settle_frames_for(irradiance: float, temperature: float) -> int:
    """Frames to reach the peak and sit there before any disturbance.

    One supervisor period with the stage off plus the walk to the peak,
    doubled.
    """
    probe = PvArray(irradiance=irradiance, temperature_c=temperature)
    return 2 * (1000 + frames_to_reach_peak(probe))


def make_ramp(rate_per_mppt: float, nominal: float, floor_fraction: float,
              settle: int, down_frames: int, hold_frames: int,
              up_frames: int) -> Callable:
    """Down at a fixed compounding rate, hold, and back up the same way.

    A real manoeuvre follows the cosine of the incidence angle and a cloud
    edge is not smooth. The test is whether the tracker keeps up with the
    rate, for which a constant-rate ramp is enough.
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
        expectation="criterion: about 99.7 per cent, 98 at worst",
    ))

    # ---- (b) cloud edge --------------------------------------------------
    # From 1000 to 150 W/m2 at 5 per cent per period takes about 37 periods,
    # well inside 4000 frames.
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
        expectation=("criterion: about 96.7 per cent with "
                     "re-anchoring, 93.1 without. The firmware has no "
                     "re-anchoring, so the second figure is the applicable "
                     "one"),
    ))

    # ---- (d) low irradiance ----------------------------------------------
    # 100 W/m2 at 60 degC puts the peak at 36.5 V. Same manoeuvre as (a).
    # The difference between the two is the effect of the slower voltage
    # loop near Isc (settling 20.8 ms against a 10 ms MPPT period).
    settle = settle_frames_for(100.0, 60.0)
    down = up = 10_000
    cases.append(Case(
        key="low",
        title="(d) low irradiance, the same manoeuvre at 100 W/m2 and 60 degC",
        irradiance=100.0, temperature=60.0, ambient=40.0,
        settle_frames=settle, disturb_frames=down + up, tail_frames=5_000,
        scenario=make_ramp(MANOEUVRE_RATE, 100.0, 0.60,
                           settle, down, 0, up),
        expectation=("no numeric criterion. The question is "
                     "how far this falls below case (a)"),
    ))

    # ---- (d2) low irradiance, harsh ---------------------------------------
    # At 100 W/m2 a relative rate is ten times weaker in absolute terms,
    # which makes (d) a mild test. The cloud rate is twenty times faster.
    # Compare with (b), the same stimulus at full sun.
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

    # ---- (d3) the same, with the floor raised --------------------------
    # In (d2) the MPP at the 15 W/m2 floor is 30.8 V, next to V_REF_MIN_V.
    # On the way back up the tracker drifts down to the 30 V clamp and stays
    # there while the MPP climbs to 36.4 V. (d2) therefore mostly measures
    # the clamp. Raising the floor to 50 W/m2 removes that.
    #
    # Cloud cases also depend on the phase of the P&O cycle at which the
    # ramp starts. tools/stimulus_phases.py runs eight phases. With the dip
    # depth matched, (b) and (d3) give the same spread.
    settle = settle_frames_for(100.0, 60.0)
    down = up = 4_000
    hold = 5_000
    cases.append(Case(
        key="low_harsh_floor",
        title="(d3) low irradiance, cloud-edge rate, floor at 50 W/m2",
        irradiance=100.0, temperature=60.0, ambient=40.0,
        settle_frames=settle, disturb_frames=down + hold + up,
        tail_frames=5_000,
        scenario=make_ramp(CLOUD_RATE, 100.0, 0.50,
                           settle, down, hold, up),
        expectation=("compare against (d2), which is the same run with the "
                     "floor at 15 W/m2, and against (b) at full sun"),
    ))

    # ---- (c) partial shading ---------------------------------------------
    # pdu_shading shows the classic lock-up does not arise in this envelope:
    # either the global peak is the high-voltage one, which a tracker coming
    # down from Voc meets first, or it is below V_REF_MIN_V and unreachable.
    # The case therefore checks that the tracker finds the best reachable
    # peak and measures what the clamp costs.
    #
    # The global peak moves from 51 V to 24 V between an outer panel at 0.45
    # and 0.44. Of the three levels, 0.60 is above the step, 0.44 on it and
    # 0.20 well below.
    # Each runs on both bypass topologies.
    for level, depth in [(0.60, "shallow"), (0.44, "at the step"),
                         (0.20, "deep")]:
        for n_groups, topo in [(2, "2x42"), (3, "3x28")]:
            def factory(lv=level, ng=n_groups):
                return ShadedPvArray(
                    cell_irradiance(np.array([1.0, 1.0, lv])), n_groups=ng)
            settle = 2 * (1000 + frames_to_reach_peak(factory()))
            cases.append(Case(
                key=f"shade_{int(level * 100)}_{topo}",
                title=(f"(c) partial shading, outer panel at {level:.2f}, "
                       f"{topo} bypass ({depth})"),
                irradiance=1000.0, temperature=25.0, ambient=25.0,
                settle_frames=settle, disturb_frames=0,
                # Room for one full sweep (13 200 frames) plus a quiet block
                # to reconverge in.
                tail_frames=60_000,
                scenario=None,
                expectation=("does the tracker find the best peak it is "
                             "allowed to reach, and what does the clamp cost"),
                reporter="shading",
                array_factory=factory,
            ))

    # ---- (f) and (g) current limit ---------------------------------------
    # One run for both, so that the release (g) sees an integrator held by
    # the limit (f). 400 W/m2 settles at about 6 A. 1000 W/m2 would give
    # 14.7 A, and the current loop has to take over and hold 14.00 A.
    settle = settle_frames_for(400.0, 0.0)
    cases.append(Case(
        key="ilimit",
        title="(f) and (g) current limit engaging and releasing",
        irradiance=400.0, temperature=0.0, ambient=25.0,
        settle_frames=settle, disturb_frames=10_000, tail_frames=10_000,
        scenario=make_step(400.0, 1000.0, settle, 10_000),
        expectation=("criteria: regulates at 14.00 A without "
                     "chattering, takeover in a few ms; on release no windup "
                     "overshoot, peak about 12 A against a steady 10"),
        v_batt=20.0,
        reporter="current",
    ))

    # ---- (f2) the same limit, reached by a ramp --------------------------
    # The step in (f) hits C_in all at once and the current peaks six control
    # periods later, before any loop can act. Since irradiance cannot step,
    # this repeats (f) with the fastest physical rate in the matrix, the
    # cloud edge.
    settle = settle_frames_for(400.0, 0.0)
    cases.append(Case(
        key="ilimit_ramp",
        title="(f2) the current limit reached by a 5 per cent per 10 ms ramp",
        irradiance=400.0, temperature=0.0, ambient=25.0,
        settle_frames=settle, disturb_frames=12_000, tail_frames=10_000,
        scenario=make_ramp_up(400.0, 1000.0, CLOUD_RATE, settle,
                              2_000, 10_000),
        expectation=("the peak here is the one worth quoting: (f) measures "
                     "the step as well as the converter"),
        v_batt=20.0,
        reporter="current",
    ))

    # ---- (i) the hardware comparator and the fault policy ----------------
    # Trip, cooldown, retry and latch, end to end. With the supervisor acting
    # once per 1000 frames and a 0.5 s cooldown (5000 frames), five retries
    # through to a latch need about 30 000 frames.
    settle = settle_frames_for(1000.0, 25.0)
    cases.append(Case(
        key="fault",
        title="(i) two cells short in the pack, and the fault policy runs",
        irradiance=1000.0, temperature=25.0, ambient=25.0,
        settle_frames=settle, disturb_frames=40_000, tail_frames=20_000,
        scenario=make_battery_short(24.0, 16.0, settle, 40_000),
        expectation=("prediction, written before the run: the comparator "
                     "trips about 58 us after the short, inside one control "
                     "period, so it beats the 10 kHz current loop; the "
                     "supervisor then clears, rearms, and does not latch, "
                     "because after a rearm the dynamic lower duty limit "
                     "holds d*v_pv at v_bus and the inductor sees no volts"),
        reporter="fault",
    ))

    return cases


def make_step(low: float, high: float, settle: int,
              high_frames: int) -> Callable:
    """A step up, held, then a step back down.

    Tests whether the current loop takes the duty from the voltage loop
    cleanly, holds it, and hands it back without windup.
    """

    def scenario(n: int, array: PvArray, plant) -> None:
        if n < settle:
            array.irradiance = low
        elif n < settle + high_frames:
            array.irradiance = high
        else:
            array.irradiance = low

    return scenario


def make_ramp_up(low: float, high: float, rate_per_mppt: float,
                 settle: int, up_frames: int, hold_frames: int) -> Callable:
    """Up at a compounding rate, hold, then back down the same way."""
    up_factor = 1.0 / _per_frame(rate_per_mppt)
    down_factor = _per_frame(rate_per_mppt)

    def scenario(n: int, array: PvArray, plant) -> None:
        if n < settle:
            array.irradiance = low
        elif n < settle + up_frames:
            array.irradiance = min(high, array.irradiance * up_factor)
        elif n < settle + up_frames + hold_frames:
            pass
        else:
            array.irradiance = max(low, array.irradiance * down_factor)

    return scenario


def make_battery_short(v_nominal: float, v_shorted: float,
                       settle: int, short_frames: int) -> Callable:
    """Cells shorting inside the pack, then the pack recovering.

    In steady state nothing reaches the trip (284 W into 24 V is 11.8 A).
    Two shorted cells take the pack from 24 V to 16 V and leave d*v_pv about
    8 V above the bus. i_L then rises at about 1.8e5 A/s and reaches 22 A
    some 58 us after the step, inside one control period.

    A dead short is not modelled: the output node time constant would fall
    below the 10 us substep and the integration diverges.
    """

    def scenario(n: int, array: PvArray, plant) -> None:
        if n < settle:
            plant.params.v_batt_v = v_nominal
        elif n < settle + short_frames:
            plant.params.v_batt_v = v_shorted
        else:
            plant.params.v_batt_v = v_nominal

    return scenario


def report_current(case: Case, log: list[Sample]) -> dict[str, float]:
    """Cases (f) and (g), which test the current limit."""
    engage = log[case.settle_frames:case.settle_frames + case.disturb_frames]
    release = log[case.settle_frames + case.disturb_frames:]

    # Takeover: frames from the step until the firmware first reports the
    # current loop in control.
    cc = [s for s in engage if "cc" in s.flags]
    takeover = (cc[0].frame - case.settle_frames) if cc else -1

    # Chattering shows as repeated transitions of the cc flag.
    transitions = 0
    prev = None
    for s in engage:
        now = "cc" in s.flags
        if prev is not None and now != prev:
            transitions += 1
        prev = now

    # Regulation is judged over the second half of the engaged window.
    held = engage[len(engage) // 2:]
    i_held = [s.i_l_true for s in held]
    mean_held = sum(i_held) / len(i_held) if i_held else 0.0

    peak_engage = max((s.i_l_true for s in engage), default=0.0)

    # Windup on release shows as a rebound after the current has bottomed
    # out. Only the frames after the trough are examined.
    steady_release = (sum(s.i_l_true for s in release[-5_000:])
                      / min(5_000, len(release))) if release else 0.0
    if release:
        trough_at = min(range(len(release)),
                        key=lambda i: release[i].i_l_true)
        trough = release[trough_at].i_l_true
        after = release[trough_at:]
        rebound = max(s.i_l_true for s in after)
    else:
        trough = rebound = 0.0
        trough_at = 0

    print(f"\n{case.title}")
    print(f"  {case.expectation}")
    print()
    print(f"  battery           {case.v_batt:.1f} V, the 6S floor")
    print(f"  step              {case.irradiance:.0f} to 1000 W/m2 at frame "
          f"{case.settle_frames}")
    print()
    # Regulated means i_L within 2 per cent of the limit for 200 frames. This
    # can happen before the cc flag sets (d_cc <= d_cv), because the voltage
    # loop may already be holding the current near the limit.
    band, hold = 0.02 * 14.0, 200
    regulated = -1
    peak_at = max(range(len(engage)), key=lambda k: engage[k].i_l_true)
    for k in range(peak_at, len(engage) - hold):
        if all(abs(x.i_l_true - 14.0) <= band
               for x in engage[k:k + hold]):
            regulated = k
            break

    print("  (f) engaging")
    print(f"    peak at         {peak_at} frames ({peak_at / 10.0:.2f} ms)")
    print(f"    regulated       {regulated} frames "
          f"({regulated / 10.0:.2f} ms) within 2 per cent, and stays"
          if regulated >= 0 else "    regulated       never within 2 per cent")
    print(f"    takeover        {takeover} frames "
          f"({takeover / 10.0:.1f} ms)" if takeover >= 0
          else "    takeover        never: the limit did not engage")
    print(f"    flag transitions {transitions}  "
          f"{'(clean)' if transitions <= 2 else '(CHATTERING)'}")
    print(f"    held current    {mean_held:.3f} A against a 14.000 A limit")
    print(f"    peak            {peak_engage:.3f} A")
    print()
    print("  (g) releasing")
    print(f"    trough          {trough:.3f} A, "
          f"{trough_at} frames after the step down")
    print(f"    steady after    {steady_release:.3f} A")
    print(f"    rebound         {rebound:.3f} A "
          f"({rebound - steady_release:+.3f} A above steady)")
    over = rebound - steady_release
    print(f"    verdict         "
          f"{'no windup overshoot' if over < 0.05 * steady_release else 'OVERSHOOT: the voltage loop was wound up'}")
    print()
    print(f"  T_ind final       {log[-1].t_ind_c:.1f} C")
    flags = sorted({f for s in log for f in s.flags.split("|") if f})
    print(f"  flags seen        {', '.join(flags)}")

    return {"held": mean_held, "takeover": float(takeover),
            "transitions": float(transitions),
            "peak": peak_engage,
            "overshoot": rebound - steady_release}


# Frames to walk the whole reference range at MPPT_STEP_V (32 V at 0.25 V per
# 10 ms): the worst case for reconverging after a sweep.
RECONVERGE_FRAMES = 13_000


def _quiet_tail(log: list[Sample]) -> list[Sample]:
    """The last unbroken run of frames with no sweep in progress.

    Frames that include part of a sweep would average a ramp.
    """
    end = len(log)
    while end > 0 and "sweeping" in log[end - 1].flags:
        end -= 1
    start = end
    while start > 0 and "sweeping" not in log[start - 1].flags:
        start -= 1
    return log[start:end]


def report_shading(case: Case, log: list[Sample]) -> dict[str, float]:
    """Case (c): which peak the firmware settles on, and what it costs.

    Power lost because the global peak is below V_REF_MIN_V is reported
    separately from power lost by the tracker.
    """
    array = case.array_factory()
    array.irradiance = case.irradiance
    array.temperature_c = case.temperature
    peaks = array.local_maxima(min_prominence_w=5.0)
    p_global, v_global = array.maximum_power()

    # Best power above the V_REF_MIN_V clamp.
    v_curve, i_curve = array._curve()
    p_curve = v_curve * i_curve
    allowed = v_curve >= V_REF_MIN_V
    p_reachable = float(p_curve[allowed].max()) if allowed.any() else 0.0

    swept = sum(1 for s in log if "sweeping" in s.flags)
    quiet = _quiet_tail(log)
    # A full sweep is 33 points at MPPT_SWEEP_DWELL (4) tracker periods each.
    # Without one before the quiet block the sweep was never exercised, and
    # the run gets no verdict.
    swept_before = sum(1 for s in log[:len(log) - len(quiet)]
                       if "sweeping" in s.flags)
    full_sweep = 33 * 4 * 100
    settled_enough = (len(quiet) >= RECONVERGE_FRAMES
                      and swept_before >= full_sweep)
    # Fall back to the raw tail so that the run still prints. The verdict
    # then marks the figure as not valid.
    tail = quiet[-5_000:] if quiet else log[-5_000:]
    v_settled = sum(s.v_pv for s in tail) / len(tail)
    p_settled = sum(s.p_array_w for s in tail) / len(tail)
    at_min = sum(1 for s in tail if "at_d_min" in s.flags) / len(tail)
    ref_min = sum(1 for s in tail
                  if abs(s.v_ref - V_REF_MIN_V) < 0.01) / len(tail)

    # Which of the peaks it landed on, by voltage.
    nearest = min(peaks, key=lambda q: abs(q[0] - v_settled)) if peaks else None

    print(f"\n{case.title}")
    print(f"  {case.expectation}")
    print()
    print(f"  bypass groups     {array.n_groups} x {84 // array.n_groups}")
    print(f"  peaks in the P-V  {len(peaks)}")
    for v, pw in peaks:
        mark = "  <- global" if abs(pw - p_global) < 1e-6 else ""
        reach = "" if v >= V_REF_MIN_V else "   (below V_REF_MIN_V)"
        print(f"      {v:6.1f} V{pw:9.1f} W{mark}{reach}")
    print()
    print(f"  global peak       {p_global:.1f} W at {v_global:.1f} V")
    print(f"  reachable peak    {p_reachable:.1f} W "
          f"(above the {V_REF_MIN_V:.0f} V clamp)")
    print(f"  settled at        {v_settled:.1f} V, {p_settled:.1f} W")
    if nearest:
        print(f"  nearest peak      {nearest[0]:.1f} V, {nearest[1]:.1f} W")
    print()
    lost_clamp = p_global - p_reachable
    lost_track = max(0.0, p_reachable - p_settled)
    print(f"  lost to the clamp {lost_clamp:7.1f} W "
          f"({100 * lost_clamp / p_global:5.1f} % of global)")
    print(f"  lost to tracking  {lost_track:7.1f} W "
          f"({100 * lost_track / p_global:5.1f} % of global)")
    print(f"  capture           {100 * p_settled / p_global:5.1f} % of global, "
          f"{100 * p_settled / max(p_reachable, 1e-9):5.1f} % of reachable")
    print()
    print(f"  sweep duty cycle  {100 * swept / len(log):5.1f} % of frames "
          f"({swept} of {len(log)})")
    print(f"  swept before      {swept_before} frames "
          f"({'a full sweep' if swept_before >= full_sweep else 'INCOMPLETE'}, "
          f"needs {full_sweep})")
    print(f"  quiet block       {len(quiet)} frames, "
          f"{'enough' if len(quiet) >= RECONVERGE_FRAMES else 'TOO SHORT'} "
          f"to reconverge (needs {RECONVERGE_FRAMES})")
    print(f"  v_ref at the floor {100 * ref_min:5.1f} % of settled frames")
    print(f"  duty at d_min      {100 * at_min:5.1f} %")
    flags = sorted({f for s in log for f in s.flags.split("|") if f})
    print(f"  flags seen        {', '.join(flags)}")

    # Judged on voltage, since with two peaks of similar height the tracker
    # can sit on the local one and still capture 99.8 per cent.
    on_global = (nearest is not None
                 and abs(nearest[0] - v_global) < 1.0
                 and abs(v_settled - v_global) < 2.0)
    if not settled_enough:
        verdict = ("no verdict: needs one complete sweep followed by a "
                   "quiet block long enough to reconverge in")
    elif on_global:
        verdict = "settled on the global peak"
    elif p_reachable < p_global - 1e-6 and abs(v_settled - v_global) > 2.0:
        verdict = ("settled on the best reachable peak; the global one is "
                   "below the clamp")
    else:
        verdict = (f"LOCKED ON A LOCAL PEAK at {v_settled:.1f} V; the global "
                   f"one is at {v_global:.1f} V and is reachable")
    print(f"  verdict           {verdict}")

    return {"sweep_duty_pct": 100.0 * swept / len(log),
            "quiet_frames": float(len(quiet)),
            "capture_global": 100 * p_settled / p_global,
            "capture_reachable": 100 * p_settled / max(p_reachable, 1e-9),
            "lost_clamp_w": lost_clamp, "lost_track_w": lost_track,
            "peaks": float(len(peaks))}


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


def report_fault(case: Case, log: list[Sample]) -> dict[str, float]:
    """Case (i): comparator trip, clear and retry, through the frame flags."""
    trip = next((s for s in log if s.fault_latched), None)
    saw_fault = next((s for s in log if "fault" in s.flags), None)
    latched = next((s for s in log if "latched" in s.flags), None)

    # Phase transitions, in order, without repeats.
    phases = []
    for s in log:
        if not phases or phases[-1] != s.phase:
            phases.append(s.phase)

    # Each falling edge of the comparator latch is one clear issued by the
    # supervisor.
    clears = 0
    prev = False
    for s in log:
        if prev and not s.fault_latched:
            clears += 1
        prev = s.fault_latched

    peak = max((s.i_l_true for s in log), default=0.0)
    recovered = any(s.phase == "running" and s.frame > (trip.frame if trip
                                                        else 0)
                    for s in log)

    print(f"\n{case.title}")
    print(f"  {case.expectation}")
    print()
    print(f"  battery           {case.v_batt:.1f} V, "
          f"shorted at frame {case.settle_frames}")
    print(f"  peak i_L          {peak:.2f} A "
          f"against a {I_TRIP_A:.0f} A threshold")
    if trip is None:
        print("  comparator        never tripped")
    else:
        delay = trip.frame - case.settle_frames
        print(f"  comparator        tripped at frame {trip.frame}, "
              f"{delay} frames after the short")
        print(f"  i_L at the trip   {trip.i_l_true:.2f} A, "
              f"duty {trip.duty:.4f}, v_bus {trip.v_bus:.2f} V")
    if saw_fault is None:
        print("  firmware          never saw the fault bit")
    else:
        print(f"  firmware saw it   frame {saw_fault.frame}")
    print(f"  clears issued     {clears}")
    print(f"  phases            {' -> '.join(phases)}")
    latched_text = f"yes at frame {latched.frame}" if latched else "no"
    print(f"  latched off       {latched_text}")
    print(f"  back to running   {'yes' if recovered else 'no'}")

    return {
        "trip_frame": float(trip.frame) if trip else -1.0,
        "peak": peak,
        "clears": float(clears),
        "latched": 1.0 if latched else 0.0,
    }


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
        # Exactly one sweep per shading run, after settling. Since the sweep
        # timer is periodic, the interval is at least half the run length.
        # The second firing then falls past the end and leaves the tail
        # quiet.
        sweep_ticks = (max(case.settle_frames + 2_000,
                           case.frames // 2 + 1)
                       if case.reporter == "shading" else None)
        log = run(case.frames, case.irradiance, case.temperature,
                  case.ambient, scenario=case.scenario, progress=False,
                  v_batt_v=case.v_batt,
                  array=(case.array_factory() if case.array_factory
                         else None),
                  sweep_interval_ticks=sweep_ticks)
        if case.reporter == "current":
            results[case.key] = report_current(case, log)
        elif case.reporter == "fault":
            results[case.key] = report_fault(case, log)
        elif case.reporter == "shading":
            results[case.key] = report_shading(case, log)
        else:
            results[case.key] = report(case, log)
        write_csv(log, Path(f"logs/stimulus_{case.key}.csv"))

    tracking = {k: v for k, v in results.items() if "disturbed" in v}
    if len(tracking) > 1:
        print(f"\n{'=' * 70}")
        print("  case          settled     under stimulus    worst instant")
        for key, r in tracking.items():
            print(f"  {key:<12}{r['settled']:>8.2f}%{r['disturbed']:>16.2f}%"
                  f"{r['worst']:>16.2f}%")
        if "manoeuvre" in tracking and "low" in tracking:
            drop = (tracking["manoeuvre"]["disturbed"]
                    - tracking["low"]["disturbed"])
            verb = "costs" if drop > 0 else "gains"
            print(f"\n  Case (d) {verb} {abs(drop):.2f} points against "
                  f"case (a) under the same stimulus.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
