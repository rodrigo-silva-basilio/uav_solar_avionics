"""Close the control loop between the plant model and the real firmware.

The host build of the firmware runs as a subprocess and exchanges frames over
stdin and stdout, one per control period: the model sends the sensor
readings, the firmware answers with a duty and its state, and the model
integrates one period forward. Since the exchange is lock step, every write
is flushed and every read waits for exactly TX_SIZE bytes. An empty read
means the firmware has exited.

    python -m src.hitl.run_hitl --frames 30000 --irradiance 1000

The stage state (FLAG_PWM_ON) comes from the firmware, since zero duty and
an open stage are different circuits. Both the sensed i_out (clamped at zero,
like the board's shunt amplifier) and the true i_L are logged. Where they
differ, the converter has left the region the plant is valid in.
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

# Same variable as firmware/Makefile.
BINARY = Path(os.environ.get("PDU_HITL_BIN", "/tmp/pdu_hitl"))

# One frame is one 100 us control period. The supervisor runs at 10 Hz and
# the tracker at 100 Hz.
FRAMES_PER_SECOND = 10_000
SUPERVISOR_EVERY = 1_000
MPPT_EVERY = 100

# Used to size the settled window and to warn when a run is too short.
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
    # Comparator latch in the model. The "fault" entry in `flags` is the
    # firmware's view of it, one frame later.
    fault_latched: bool
    t_ind_c: float
    irradiance: float
    p_array_w: float
    p_available_w: float
    phase: str
    flags: str
    isr_cycles: int


class MaxPowerCache:
    """Available peak power by table lookup over irradiance.

    A full maximum_power() sweep every frame is too slow, and the stimuli
    move irradiance every frame. The table holds peak power per unit
    irradiance (about 0.19 W per W/m2 at 100 W/m2, 0.28 at 1000), which is
    smooth enough that linear interpolation is accurate to the sixth
    decimal. This is the denominator of the tracking efficiency. The table
    is rebuilt if the cell temperature changes.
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
        # Copy the simulated array so that a shaded array gets its own
        # curve.
        probe = copy.copy(self._array)
        probe.temperature_c = temp_c
        step = self.GRID_MAX_W / (self.GRID_POINTS - 1)
        self._g = [i * step for i in range(self.GRID_POINTS)]
        self._specific = []
        for g in self._g:
            if g <= 0.0:
                # Placeholder, overwritten with the value at the next grid
                # point after the loop.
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
            # Above the grid, hold the last ratio.
            return self._specific[-1] * g
        frac = (g - self._g[i]) / step
        ratio = self._specific[i] * (1.0 - frac) + self._specific[i + 1] * frac
        return ratio * g


def _read_exact(stream, n: int) -> bytes | None:
    """Read exactly n bytes from a pipe, or None at end of file."""
    buf = bytearray()
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return bytes(buf)


def frames_to_reach_peak(array: PvArray) -> int:
    """Frames the tracker needs to walk from its seed down to the peak.

    main.c seeds the reference one MPPT_STEP_V below the open-circuit voltage
    measured before the stage starts, then moves one step per MPPT period.
    This is an upper bound: across the envelope it is one to two tracker
    steps later than the frame where the array first comes within 0.1 per
    cent of its peak, because the top of the P-V curve is flat.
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
    may change irradiance, temperature or the battery voltage. None gives a
    run at constant conditions.
    """
    if not BINARY.exists():
        raise SystemExit(f"{BINARY} not built. Run: make -C firmware")

    array = array if array is not None else PvArray(
        irradiance=irradiance, temperature_c=temperature_c)
    array.irradiance = irradiance
    array.temperature_c = temperature_c
    # The battery voltage is a parameter because at 24 V the array cannot
    # reach the 14 A limit anywhere in the envelope. Cases (f) and (g) run
    # at the 6S floor of 20 V.
    plant = Plant(array=array, params=PlantParams(v_batt_v=v_batt_v),
                  t_ambient_c=ambient_c)
    plant.t_ind_c = ambient_c
    peak = MaxPowerCache(array)

    stderr_path = Path("logs/firmware_stderr.txt")
    stderr_path.parent.mkdir(exist_ok=True)

    log: list[Sample] = []
    started = time.monotonic()

    # A run of a few seconds never reaches the ten-minute sweep interval. A
    # stimulus can shorten it through the environment (see hal_hitl.c).
    child_env = dict(os.environ)
    if sweep_interval_ticks:
        child_env["HITL_SWEEP_INTERVAL_TICKS"] = str(sweep_interval_ticks)

    # stderr goes to a file: an undrained pipe would fill and deadlock.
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
                # The comparator is hardware. The model owns the latch and
                # the firmware only sees the flag.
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

                # Level-triggered: re-latches if the overcurrent persists.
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

    `skip` drops the opening frames, where the stage is still off or the
    tracker is still walking down from its seed. Counting those would
    measure start-up.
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
        # With no body diodes in the switching plant, negative i_L is outside
        # its valid region. Not a fault.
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
        # Irradiance needs six decimals: the smallest per-frame step in the
        # stimuli is 2.6 mW/m2 (the manoeuvre at 100 W/m2).
        #
        # The columns are listed by hand for per-column formatting and are
        # checked against Sample.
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
    # The stage stays off until the first supervisor call.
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
