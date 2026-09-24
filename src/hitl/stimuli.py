"""The HITL stimulus matrix of the HITL guide, Part E.

    python -m src.hitl.stimuli            every case
    python -m src.hitl.stimuli manoeuvre  one of them, by key

Cases here: (a) manoeuvre, (b) cloud edge, (c) partial shading in six
variants, (d) to (d3) low irradiance, (f) and (g) the current limit, which
run at a 20 V bus because at 24 V the array cannot reach 14 A anywhere in
the envelope, and (i) the fault policy end to end.

Not here: (e) panel-absent detection, which the averaged plant cannot
reproduce (see hitl_plant._derivatives), and (h) the duty sweep, which earns
its place on the bench where the curve is unknown; in the HITL the model
knows the true peak and run_hitl already logs the ratio to it.

Each case settles the converter first and only then perturbs it, and the
tracking figure is taken over the disturbance rather than over the run. A
figure that includes the cold start measures the walk down from open circuit
and would swamp everything here.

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
    v_batt: float = 24.0
    reporter: str = "tracking"
    array_factory: Callable | None = None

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

    # ---- (d3) the same, with the floor raised --------------------------
    # Case (d2) attributes 2.31 points to the voltage loop settling in
    # 20.8 ms against a 10 ms tracker period. Part of that belongs
    # somewhere else: the ramp bottoms out at 15 W/m2, where the array
    # gives about 3 W and the power difference between two 0.25 V steps
    # falls below what the tracker can measure. That is a plateau, not a
    # slow loop, and mppt.c holds direction rather than reversing only when
    # both readings are under P_ZERO_W, which they are not here.
    #
    # Same stimulus, same rate, floor at 50 W/m2 instead of 15. Whatever
    # difference remains between this and (d2) is the plateau; whatever
    # this still loses against case (b) is the loop.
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
    # The matrix asked whether P&O locks onto a local maximum. The static
    # analysis says the classic lock-up does not arise in this envelope:
    # either the global peak is the high-voltage one, which a tracker
    # descending from Voc meets first, or it sits below V_REF_MIN_V and no
    # tracker can reach it. So the case measures two things instead: that
    # the tracker does find the best reachable peak, and what the clamp
    # costs when the global one is out of bounds.
    #
    # Three depths, chosen from the curve rather than round numbers. The
    # global peak crosses from 51 V to 24 V between an outer panel at 0.45
    # and at 0.44, so 0.60 is comfortably above it, 0.44 is on it, and 0.20
    # is well below. Each runs on both bypass topologies, because aligning
    # the groups with the panels is the recommendation that comes out of
    # pdu_shading and this is where it gets tested against firmware.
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
                # Long enough for a full sweep (13 200 frames) plus a quiet
                # block the tracker can reconverge in. A shorter tail leaves
                # the report averaging over the sweep itself.
                tail_frames=60_000,
                scenario=None,
                expectation=("does the tracker find the best peak it is "
                             "allowed to reach, and what does the clamp cost"),
                reporter="shading",
                array_factory=factory,
            ))

    # ---- (f) and (g) current limit ---------------------------------------
    # One run covers both: the limit cannot be released before it has
    # engaged, and the windup the release tests is whatever the engaged
    # period accumulated. Splitting them into two runs would test the
    # release against an integrator that was never wound.
    #
    # 400 W/m2 settles at about 6 A, well clear of the limit. The step to
    # 1000 asks for 14.7 A, so the current loop has to take over and hold
    # 14.00. The step back releases it.
    settle = settle_frames_for(400.0, 0.0)
    cases.append(Case(
        key="ilimit",
        title="(f) and (g) current limit engaging and releasing",
        irradiance=400.0, temperature=0.0, ambient=25.0,
        settle_frames=settle, disturb_frames=10_000, tail_frames=10_000,
        scenario=make_step(400.0, 1000.0, settle, 10_000),
        expectation=("guide criteria: regulates at 14.00 A without "
                     "chattering, takeover in a few ms; on release no windup "
                     "overshoot, peak about 12 A against a steady 10"),
        v_batt=20.0,
        reporter="current",
    ))

    # ---- (f2) the same limit, reached by a ramp --------------------------
    # The step in (f) is what the criterion names, and it produces a peak
    # that owes as much to the step being instantaneous as to the converter:
    # the input capacitor takes the whole irradiance change at once, drives
    # the inductor, and the current peaks six control periods later, before
    # any loop could have answered.
    #
    # Irradiance does not step. The harshest rate anywhere in this matrix is
    # the cloud edge at 5 per cent per 10 ms, which is a cloud clearing
    # rather than a cloud arriving. Same endpoints, same limit, a transient
    # that could physically happen.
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
    # The first stimulus that exercises trip, cooldown, retry and latch end
    # to end. Until now the policy was only ever driven by unit tests that
    # passed `fault` in as an argument, and that is exactly where
    # FAULT_COOLDOWN_S sat wrong by a factor of five for weeks.
    #
    # Sized in frames, not seconds: the supervisor acts once per thousand
    # frames, the cooldown is 0.5 s or 5000 frames, and the retry budget is
    # five, so a full episode through to a latch needs about 30 000.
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

    A step rather than a ramp because that is what the criterion names, and
    because the question here is not whether the tracker keeps up. It is
    whether the current loop takes the duty away from the voltage loop
    cleanly, holds it, and gives it back without the integrator having wound
    up in the meantime.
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
    """Up at a compounding rate, hold, then back down the same way.

    The mirror of make_ramp. Used where the question is what the current does
    when the array suddenly has more to give, rather than less.
    """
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

    Nothing in steady state reaches the trip: the array delivers 284 W, so
    at 24 V the bus current tops out near 11.8 A and the current limit is
    already out of reach. The comparator only earns its place in a
    transient, and it needs the bus to fall out from under a duty that was
    right a moment earlier.

    An internal short is the honest way to produce that. Two cells taking a
    6S pack from 24 V to 16 V leaves d*v_pv about 8 V above the bus, which
    drives the inductor at 1.8e5 A/s: 22 A arrives about 58 us after the
    step, inside one control period. The current loop runs at 10 kHz and
    physically cannot answer in time. That is the point of the case.

    A dead short is deliberately not modelled here. With r_batt at 5 mOhm
    the output node has a 23 us time constant against a 10 us substep, and
    the integrator diverges rather than the converter. That is a limit of
    the model, not a result, and pretending otherwise would be reporting an
    artefact.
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
    """Cases (f) and (g), which are about the limit rather than the peak."""
    engage = log[case.settle_frames:case.settle_frames + case.disturb_frames]
    release = log[case.settle_frames + case.disturb_frames:]

    # Takeover: frames from the step until the current loop first owns the
    # duty. The flag comes from the firmware, not from inference.
    cc = [s for s in engage if "cc" in s.flags]
    takeover = (cc[0].frame - case.settle_frames) if cc else -1

    # Chattering is the loop handing the duty back and forth. Counting
    # transitions of the flag measures it directly; a settled handoff shows
    # one transition, not many.
    transitions = 0
    prev = None
    for s in engage:
        now = "cc" in s.flags
        if prev is not None and now != prev:
            transitions += 1
        prev = now

    # Regulation is judged over the last half of the engaged window, after
    # any takeover transient.
    held = engage[len(engage) // 2:]
    i_held = [s.i_l_true for s in held]
    mean_held = sum(i_held) / len(i_held) if i_held else 0.0

    peak_engage = max((s.i_l_true for s in engage), default=0.0)

    # The release is a fall followed by a settle, and the question is whether
    # anything comes back up afterwards. Measuring from the start of the
    # window measures the fall, which is not what (g) asks. So: find where
    # the current bottoms out, and look only after that.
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
    # When the current is regulated, which is not the same question as which
    # loop owns the duty. The cc flag marks d_cc <= d_cv; before that the
    # voltage loop can be holding the current near the limit on its own, and
    # here it does. Regulation is what the criterion is about.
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


# The tracker needs this many frames to walk the whole reference range at
# MPPT_STEP_V, which is the worst case for reconverging after a sweep leaves
# it somewhere unhelpful: 32 V of range at 0.25 V per 10 ms period. A quiet
# block shorter than this cannot be called settled.
RECONVERGE_FRAMES = 13_000


def _quiet_tail(log: list[Sample]) -> list[Sample]:
    """The last unbroken run of frames with no sweep in progress.

    Averaging over frames that mix sweeping and perturbing reports the mean
    of a ramp as a settled voltage: case (c) produced 55.2 V and 55.5 V that
    way, neither of which is a peak on any curve, and the figure moved
    between 1.4 and 100 per cent of capture purely with where the sweep
    happened to fall relative to the window.
    """
    end = len(log)
    while end > 0 and "sweeping" in log[end - 1].flags:
        end -= 1
    start = end
    while start > 0 and "sweeping" not in log[start - 1].flags:
        start -= 1
    return log[start:end]


def report_shading(case: Case, log: list[Sample]) -> dict[str, float]:
    """Case (c): which peak the firmware settles on, not just what it lost.

    The distinction is the whole point. Two mechanisms can cost power here
    and they need different answers: the tracker climbing the wrong hill is
    an algorithm problem, and the global peak sitting below V_REF_MIN_V is a
    constant problem. A figure that only reports efficiency attributes both
    to the tracker.
    """
    array = case.array_factory()
    array.irradiance = case.irradiance
    array.temperature_c = case.temperature
    peaks = array.local_maxima(min_prominence_w=5.0)
    p_global, v_global = array.maximum_power()

    # The best the firmware is allowed to reach, given the clamp. Anything
    # between this and the global peak is the constant's doing, not the
    # tracker's.
    v_curve, i_curve = array._curve()
    p_curve = v_curve * i_curve
    allowed = v_curve >= V_REF_MIN_V
    p_reachable = float(p_curve[allowed].max()) if allowed.any() else 0.0

    swept = sum(1 for s in log if "sweeping" in s.flags)
    quiet = _quiet_tail(log)
    # A full sweep is 33 points at MPPT_SWEEP_DWELL tracker periods each.
    # Requiring one before the quiet block is not pedantry: at a six second
    # interval the shallow case ran to completion with zero sweeping frames
    # and the report still called it settled, which would have certified a
    # run in which the algorithm under test never executed. A long quiet
    # block is evidence of nothing on its own.
    swept_before = sum(1 for s in log[:len(log) - len(quiet)]
                       if "sweeping" in s.flags)
    full_sweep = 33 * 4 * 100
    settled_enough = (len(quiet) >= RECONVERGE_FRAMES
                      and swept_before >= full_sweep)
    # Fall back to the raw tail only so the run still prints something; the
    # verdict below says the figure is not to be trusted.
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
    # The two losses, separated.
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

    # Judged on where it landed, not on how much it got. With two peaks of
    # similar height the tracker can settle on the local one and still score
    # 99.8 per cent, which is a coincidence of the curve rather than a
    # success: shade_60_3x28 does exactly that. Comparing voltages says
    # which hill it climbed.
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
    """Case (i): the fault policy, end to end, for the first time.

    Everything before this exercised the policy with `fault` passed straight
    in as an argument. Here the comparator is in the model, the bit travels
    in the frame, and the supervisor answers on its own timebase.
    """
    trip = next((s for s in log if s.fault_latched), None)
    saw_fault = next((s for s in log if "fault" in s.flags), None)
    latched = next((s for s in log if "latched" in s.flags), None)

    # Phase transitions, in order, without repeats.
    phases = []
    for s in log:
        if not phases or phases[-1] != s.phase:
            phases.append(s.phase)

    # Each clear shows up as the latch going false while the firmware is
    # still in fault. Counting them counts the retries actually spent.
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
        # Fire one sweep just after settling, leaving the tail free for
        # the sweep itself plus a quiet block to reconverge in. Derived from
        # the case because settling times differ by a factor of four across
        # the six, and a single global interval cannot suit them all: the
        # quiet block at the end of a run is the remainder of the run length
        # over the interval, so a longer run moves it rather than growing it.
        # One sweep per run, placed after settling. The counter is
        # periodic, so an interval merely larger than settle_frames fires
        # again later and eats the quiet block: at 22 834 the deep case
        # swept twice and left 5935 frames. Requiring the second firing to
        # fall past the end of the run makes the interval half the run
        # length, which lands the single sweep past settling in every case
        # and leaves the rest of the tail quiet.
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
