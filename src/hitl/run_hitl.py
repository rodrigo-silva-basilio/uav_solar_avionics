"""Close the control loop between the plant model and the real firmware.

The firmware binary runs as a subprocess and speaks the frame protocol over
stdin and stdout. Each frame is one control period: the model sends what the
sensors would report, the firmware answers with a duty and its state, and the
model integrates forward. Nothing runs free, so a run costs frames rather
than seconds.

    python -m src.hitl.run_hitl --frames 30000 --irradiance 1000

Why this is not test_protocol with a loop around it. That module sends every
frame at once and reads the replies afterwards, which is only valid when the
stimulus does not depend on the reply. Here it does: the duty coming back
determines the next measurement. So the exchange is lock step, one frame at a
time, and that brings a failure mode of its own. If both sides wait for each
other nothing moves and the run hangs forever, which is why every write is
flushed, every read asks for exactly TX_SIZE bytes, and an empty read is
treated as the firmware having exited rather than as a short read.

The stage state travels on the wire, and it has to. The firmware reports zero
duty whenever the stage is open, but zero duty and an open stage are
different circuits: zero duty has the low side conducting for the whole
period, while an open stage offers the inductor current no path at all. A
model given only the duty integrates the first when it should integrate the
second, and drives the inductor to hundreds of amps in reverse during the
frames before the supervisor starts. Deriving the stage state in Python from
the phase would duplicate supervisor_wants_pwm, so the firmware sends it.

Two currents are logged, and the difference between them matters. The
firmware sees i_out clamped at zero, because the shunt amplifier on the board
cannot report a reversed current. The plant knows the true i_L. In normal
operation they agree; where they diverge the converter has left the region
the model is valid in.
"""
from __future__ import annotations

import argparse
import copy
import csv
import os
import subprocess
import sys
import time
from dataclasses import dataclass, fields
from pathlib import Path

from src.hitl.hitl_plant import Plant, PlantParams
from src.hitl.protocol import (FLAG_FAULT_CLEAR, FLAG_PWM_ON, RX_FLAG_FAULT,
                               TX_SIZE, pack_measurements,
                               unpack_reply)
from src.hitl.pv_source import PvArray
from src.utils.params_h import define

# Same variable as firmware/Makefile, so a baseline and a candidate build can
# run side by side without overwriting each other's binary.
BINARY = Path(os.environ.get("PDU_HITL_BIN", "/tmp/pdu_hitl"))

# The control period is 100 us, so one simulated second is ten thousand
# frames. The supervisor runs at 10 Hz and therefore acts once per thousand,
# and the tracker at 100 Hz once per hundred. Everything here is dimensioned
# in frames because there is no wall clock in lock step.
FRAMES_PER_SECOND = 10_000
SUPERVISOR_EVERY = 1_000
MPPT_EVERY = 100

# From params.h, used only to size the settled window and to warn that a run
# is too short to reach the peak. Read rather than mirrored, so a change to
# the tracker cannot leave the window sized for the old one.
MPPT_STEP_V = define("MPPT_STEP_V")
V_REF_MIN_V = define("V_REF_MIN_V")
V_REF_MAX_V = define("V_REF_MAX_V")


@dataclass
class Sample:
    """One control period, as both sides saw it."""

    frame: int
    t_s: float
    duty: float
    v_ref: float
    i_limit: float
    pwm_on: bool
    v_pv: float
    i_pv: float
    v_bus: float
    i_out_sensor: float
    i_l_true: float
    # The comparator latch, as the model holds it. Distinct from the FAULT
    # flag in `flags`, which is what the firmware made of it a frame later.
    fault_latched: bool
    t_ind_c: float
    irradiance: float
    p_array_w: float
    p_available_w: float
    phase: str
    flags: str
    isr_cycles: int


class MaxPowerCache:
    """Available peak power, by table lookup rather than by sweeping.

    array.maximum_power costs a twenty thousand point sweep. Holding the
    answer until irradiance changes was enough while it only changed once a
    run, but every stimulus in the matrix moves it continuously, and forty
    thousand sweeps per run is not affordable.

    What is tabulated is peak power divided by irradiance rather than peak
    power itself. That ratio runs from about 0.19 W per W/m2 at 100 to 0.28
    at 1000 and is smooth and almost flat, so linear interpolation between
    grid points is accurate to the sixth decimal, where interpolating the
    power directly would lose the fourth. The distinction matters because
    this is the denominator of the tracking efficiency, and the figure being
    reported is 99.99 per cent.

    The table is rebuilt if temperature moves, which no case in the matrix
    does mid-run.
    """

    GRID_POINTS = 193
    GRID_MAX_W = 1200.0
    SWEEP_POINTS = 3000

    def __init__(self, array: PvArray) -> None:
        self._array = array
        self._temp: float | None = None
        self._g: list[float] = []
        self._specific: list[float] = []

    def _build(self, temp_c: float) -> None:
        # Derived from the array being simulated rather than built fresh.
        # With a uniform array the two are the same; with a shaded one they
        # are not, and a denominator taken from the uniform curve would put
        # the tracking figure near 50 per cent with the tracker doing
        # nothing wrong. This is the denominator of the headline number.
        probe = copy.copy(self._array)
        probe.temperature_c = temp_c
        step = self.GRID_MAX_W / (self.GRID_POINTS - 1)
        self._g = [i * step for i in range(self.GRID_POINTS)]
        self._specific = []
        for g in self._g:
            if g <= 0.0:
                # Extrapolated from the first real point below, so the ratio
                # stays finite at the origin instead of dividing by zero.
                self._specific.append(0.0)
                continue
            probe.irradiance = g
            self._specific.append(
                probe.maximum_power(n_points=self.SWEEP_POINTS)[0] / g)
        if len(self._specific) > 1:
            self._specific[0] = self._specific[1]
        self._temp = temp_c

    def get(self) -> float:
        if self._array.temperature_c != self._temp:
            self._build(self._array.temperature_c)
        g = self._array.irradiance
        if g <= 0.0:
            return 0.0
        step = self.GRID_MAX_W / (self.GRID_POINTS - 1)
        i = int(g / step)
        if i >= self.GRID_POINTS - 1:
            # Above the grid, hold the last ratio rather than extrapolate.
            return self._specific[-1] * g
        frac = (g - self._g[i]) / step
        ratio = self._specific[i] * (1.0 - frac) + self._specific[i + 1] * frac
        return ratio * g


def _read_exact(stream, n: int) -> bytes | None:
    """Reads on a pipe come back short whenever the writer has not finished.
    Returns None at end of file, which here means the firmware has died."""
    buf = bytearray()
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return bytes(buf)


def frames_to_reach_peak(array: PvArray) -> int:
    """How long the tracker needs to walk from its seed down to the peak.

    main.c seeds the tracker one step below the panel voltage measured with
    the stage still open, which is the true open-circuit voltage, and then
    steps MPPT_STEP_V once per MPPT period. So the distance is Voc - V_mpp,
    both of which move with irradiance and temperature: at 1000 W/m2 it runs
    from 7.2 V at -20 degC to 8.5 V at 60.

    An earlier version used V_REF_MAX_V as the start, which was true of the
    firmware before the seed was fixed. It overstated the walk by half at
    25 degC, and a settled window that starts too late is as misleading as
    one that starts too early: it hides whatever the converter does in
    between.

    This is an upper bound rather than an estimate. Measured against nine
    runs across the envelope it sits one to two tracker steps beyond the
    frame where the array first reaches 0.1 per cent of its peak, because
    the top of the P-V curve is flat enough to be within tolerance before
    the reference arrives exactly. Erring long by two steps is the right
    direction for a window meant to exclude the transient.
    """
    voc = array.voltage(0.0)
    seed = min(max(voc - MPPT_STEP_V, V_REF_MIN_V), V_REF_MAX_V)
    v_mpp = array.maximum_power()[1]
    steps = max(0.0, (seed - v_mpp) / MPPT_STEP_V)
    return int(steps * MPPT_EVERY)


def run(frames: int,
        irradiance: float,
        temperature_c: float,
        ambient_c: float,
        scenario=None,
        progress: bool = True,
        v_batt_v: float = 24.0,
        array=None,
        sweep_interval_ticks: int | None = None) -> list[Sample]:
    """Exchange `frames` frames with the firmware and return the log.

    `scenario` is called once per frame as scenario(frame, array, plant) and
    may move irradiance or temperature. It is the hook the stimulus matrix
    will use; leaving it None gives a constant condition run.
    """
    if not BINARY.exists():
        raise SystemExit(f"{BINARY} not built. Run: make -C firmware")

    array = array if array is not None else PvArray(
        irradiance=irradiance, temperature_c=temperature_c)
    array.irradiance = irradiance
    array.temperature_c = temperature_c
    # The battery voltage is a parameter because the current limit is out of
    # reach at 24 V: the array cannot deliver 14 A into a charged pack
    # anywhere in the envelope. Cases (f) and (g) run at the 6S floor.
    plant = Plant(array=array, params=PlantParams(v_batt_v=v_batt_v),
                  t_ambient_c=ambient_c)
    plant.t_ind_c = ambient_c
    peak = MaxPowerCache(array)

    stderr_path = Path("logs/firmware_stderr.txt")
    stderr_path.parent.mkdir(exist_ok=True)

    log: list[Sample] = []
    started = time.monotonic()

    # stderr goes to a file rather than a pipe on purpose: the firmware writes
    # diagnostics there, and a pipe nobody drains fills up and deadlocks the
    # writer as surely as a missing flush would.
    # A few-second run cannot reach a ten minute interval, so a stimulus
    # may shorten it. Derived from the case rather than tried by hand: the
    # quiet block at the end of a run is the remainder of the run length
    # over the interval, so lengthening a run moves that block instead of
    # growing it, and no single global value suits cases whose settling
    # times differ by a factor of four.
    child_env = dict(os.environ)
    if sweep_interval_ticks:
        child_env["HITL_SWEEP_INTERVAL_TICKS"] = str(sweep_interval_ticks)

    with open(stderr_path, "wb") as errf, \
            subprocess.Popen([str(BINARY)],
                             stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE,
                             stderr=errf,
                             env=child_env,
                             bufsize=0) as proc:
        try:
            for n in range(frames):
                if scenario is not None:
                    scenario(n, array, plant)

                v_pv, i_pv, v_bus, i_out, t_ind = plant.measurements()
                # The comparator lives on the board, so the model owns it
                # and the firmware only observes. Same discipline as
                # pwm_on: nothing is inferred from the duty.
                rx_flags = RX_FLAG_FAULT if plant.fault_latched else 0
                proc.stdin.write(
                    pack_measurements(n & 0xFFFF, v_pv, i_pv, v_bus,
                                      i_out, t_ind, rx_flags))
                proc.stdin.flush()

                raw = _read_exact(proc.stdout, TX_SIZE)
                if raw is None:
                    raise SystemExit(
                        f"firmware exited after {n} frames. "
                        f"See {stderr_path}.")
                reply = unpack_reply(raw)
                if reply.seq != (n & 0xFFFF):
                    raise SystemExit(
                        f"frame {n}: firmware answered seq {reply.seq}. "
                        "The two sides are no longer in step.")

                pwm_on = bool(reply.flags & FLAG_PWM_ON)

                # Level-triggered, as the HRTIM fault input is: clearing
                # while the condition persists simply re-latches.
                if reply.flags & FLAG_FAULT_CLEAR:
                    plant.clear_fault()

                log.append(Sample(
                    frame=n,
                    t_s=n / FRAMES_PER_SECOND,
                    duty=reply.duty,
                    v_ref=reply.v_ref,
                    i_limit=reply.i_limit,
                    pwm_on=pwm_on,
                    v_pv=plant.v_pv,
                    i_pv=i_pv,
                    v_bus=plant.v_bus,
                    i_out_sensor=i_out,
                    i_l_true=plant.i_l,
                    fault_latched=plant.fault_latched,
                    t_ind_c=plant.t_ind_c,
                    irradiance=array.irradiance,
                    p_array_w=plant.array_power_w,
                    p_available_w=peak.get(),
                    phase=reply.phase_name,
                    flags="|".join(reply.flag_names()),
                    isr_cycles=reply.isr_cycles,
                ))

                plant.step(reply.duty, pwm_on=pwm_on)

                if progress and frames >= 10_000 and n % (frames // 10) == 0:
                    pct = 100 * n // frames
                    print(f"  {pct:>3}%  {n:>7} frames  "
                          f"{time.monotonic() - started:5.1f} s",
                          file=sys.stderr)
        finally:
            if proc.poll() is None:
                proc.stdin.close()
                proc.terminate()
                proc.wait(timeout=5)

    return log


def tracking_efficiency(log: list[Sample], skip: int = 0) -> float:
    """Energy captured over energy available, by frame count.

    `skip` drops the opening transient. While the stage is off, and while the
    tracker is still walking down from its starting reference, the converter
    is genuinely away from the peak, and counting that against the tracker
    measures startup rather than tracking. Both figures are reported because
    they answer different questions.
    """
    window = log[skip:]
    if not window:
        return 0.0
    available = sum(s.p_available_w for s in window)
    if available <= 0.0:
        return 0.0
    return sum(s.p_array_w for s in window) / available


def summarise(log: list[Sample], settled_from: int | None = None) -> None:
    if settled_from is None:
        settled_from = len(log) // 2
    settled_from = min(settled_from, len(log) - 1)

    reversed_frames = [s for s in log if s.i_l_true < -0.01]
    phases: list[str] = []
    for s in log:
        if not phases or phases[-1] != s.phase:
            phases.append(s.phase)
    running = [s for s in log if s.pwm_on]

    print()
    print(f"  frames            {len(log)}  "
          f"({len(log) / FRAMES_PER_SECOND:.3f} s simulated)")
    print(f"  phases seen       {' -> '.join(phases)}")
    print(f"  stage on from     "
          f"{running[0].frame if running else 'never'}")
    print(f"  final phase       {log[-1].phase}")
    print(f"  final duty        {log[-1].duty:.4f}")
    print(f"  final v_ref       {log[-1].v_ref:.2f} V")
    print(f"  final i_limit     {log[-1].i_limit:.2f} A")
    print(f"  final V_pv        {log[-1].v_pv:.2f} V")
    print(f"  final i_L         {log[-1].i_l_true:.2f} A")
    print(f"  final T_ind       {log[-1].t_ind_c:.1f} C")
    print(f"  peak i_L          {max(s.i_l_true for s in log):.2f} A")
    print(f"  final power       {log[-1].p_array_w:.1f} W of "
          f"{log[-1].p_available_w:.1f} W available")
    print(f"  tracking eta      {100 * tracking_efficiency(log):.2f}% overall")
    print(f"                    "
          f"{100 * tracking_efficiency(log, settled_from):.2f}% from frame "
          f"{settled_from}")

    if reversed_frames:
        # While switching, the plant has no body diodes, so anything below
        # zero is outside the region it models. A statement about validity,
        # not a fault.
        worst = min(s.i_l_true for s in reversed_frames)
        print(f"  [!] inductor current went negative on "
              f"{len(reversed_frames)} frames, minimum {worst:.2f} A.")
        print("      Outside the region the plant models.")

    flagged = sorted({f for s in log for f in s.flags.split("|") if f})
    print(f"  flags seen        {', '.join(flagged) if flagged else 'none'}")


def write_csv(log: list[Sample], path: Path) -> None:
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        header = ["frame", "t_s", "duty", "v_ref", "i_limit",
                  "pwm_on", "v_pv", "i_pv",
                  "v_bus", "i_out_sensor", "i_l_true", "fault_latched",
                  "t_ind_c",
                  "irradiance", "p_array_w", "p_available_w", "phase",
                  "flags", "isr_cycles"]
        # Formatting is not checked here and has bitten once. Irradiance
        # was written at one decimal, which is finer than the step at 1000
        # W/m2 and coarser than it at 100: the same compounding ramp came
        # out smooth in one run and as stairs in the other, and any analysis
        # that classified frames by whether irradiance changed counted a
        # quarter of the real ones. The tracking figures were never
        # affected, since power is written at four decimals, but three
        # separate readings of the ramp were wrong before that showed up.
        # The smallest step in the matrix is the manoeuvre at 0.0026 per
        # cent per frame, or 2.6 mW/m2 at 100 W/m2.
        #
        # This header, the row built below and the Sample fields are three
        # copies of one truth. Per-column formatting is why the lists are
        # written out rather than generated, but nothing enforced that they
        # agreed, and a column added to Sample alone would have shifted
        # every value silently. That is the shape of defect that had
        # check_constants.py reporting a stale cooldown for a day.
        expected = [f.name for f in fields(Sample)]
        if header != expected:
            raise SystemExit(
                "write_csv columns have drifted from Sample:\n"
                f"  csv    {header}\n"
                f"  Sample {expected}")
        writer.writerow(header)
        for s in log:
            writer.writerow([s.frame, f"{s.t_s:.6f}", f"{s.duty:.6f}",
                             f"{s.v_ref:.4f}", f"{s.i_limit:.4f}",
                             int(s.pwm_on), f"{s.v_pv:.4f}", f"{s.i_pv:.4f}",
                             f"{s.v_bus:.4f}", f"{s.i_out_sensor:.4f}",
                             f"{s.i_l_true:.4f}", int(s.fault_latched),
                             f"{s.t_ind_c:.3f}",
                             f"{s.irradiance:.6f}", f"{s.p_array_w:.4f}",
                             f"{s.p_available_w:.4f}", s.phase, s.flags,
                             s.isr_cycles])


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--frames", type=int, default=30_000,
                   help="control periods to run; 10000 is one second")
    p.add_argument("--irradiance", type=float, default=1000.0, help="W/m2")
    p.add_argument("--temperature", type=float, default=25.0,
                   help="cell temperature, degC")
    p.add_argument("--ambient", type=float, default=25.0,
                   help="ambient for the inductor thermal model, degC")
    p.add_argument("--csv", type=Path, default=Path("logs/hitl_run.csv"))
    args = p.parse_args()

    probe = PvArray(irradiance=args.irradiance,
                    temperature_c=args.temperature)
    p_peak, v_peak = probe.maximum_power()
    walk = frames_to_reach_peak(probe)
    # The stage is off until the supervisor first runs, and the tracker only
    # starts walking after that.
    needed = SUPERVISOR_EVERY + walk

    print(f"binary   {BINARY}")
    print(f"stimulus {args.irradiance:.0f} W/m2, cell {args.temperature:.0f} C,"
          f" ambient {args.ambient:.0f} C")
    print(f"peak     {p_peak:.1f} W at {v_peak:.2f} V")
    print(f"length   {args.frames} frames "
          f"({args.frames / FRAMES_PER_SECOND:.3f} s, "
          f"{args.frames // SUPERVISOR_EVERY} supervisor calls)")
    if args.frames < needed:
        print(f"  [!] the tracker needs about {needed} frames to walk from "
              f"its seed near {probe.voltage(0.0):.1f} V down to the peak.")
        print("      This run stops before it gets there, so the tracking "
              "figure will measure the walk.")
    print()

    log = run(args.frames, args.irradiance, args.temperature, args.ambient)
    summarise(log, settled_from=needed)
    write_csv(log, args.csv)
    print(f"\n  log written to {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
