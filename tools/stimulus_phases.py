"""Run the tracking and current stimuli at several phases of the P&O cycle.

In steady state P&O cycles through three reference levels with a period of
four tracker periods (40 ms). The result of a stimulus depends on where in
that cycle it starts. On a fast rise in irradiance the tracker keeps its
last direction and at some phases first moves the wrong way. The cloud
edge case, for example, gives 96.24 per cent at the phase stimuli.py uses
and 89.36 per cent at another. Each case is therefore run at eight start
offsets 5 ms apart, covering one full cycle.

The offset is applied by delaying the whole scenario, with the settling
window extended by 10 000 frames plus the offset.

Run from the repository root, after building the HITL binary:
    python3 -m tools.stimulus_phases                  # all tracking cases
    python3 -m tools.stimulus_phases cloud ilimit     # selected cases
"""
from __future__ import annotations

import contextlib
import dataclasses
import io
import sys

from src.hitl.stimuli import (build_cases, report, report_current,
                              report_fault, run)

OFFSETS = (0, 50, 100, 150, 200, 250, 300, 350)   # frames, 0.1 ms each
EXTRA_SETTLE = 10_000
TRACKING = ("manoeuvre", "cloud", "low", "low_harsh", "low_harsh_floor")


def run_shifted(case, offset: int) -> dict:
    orig = case.scenario
    shift = EXTRA_SETTLE + offset

    def scenario(n, array, plant):
        if orig is not None:
            orig(max(0, n - shift), array, plant)

    shifted = dataclasses.replace(case,
                                  settle_frames=case.settle_frames + shift,
                                  scenario=scenario)
    log = run(shifted.frames, shifted.irradiance, shifted.temperature,
              shifted.ambient, scenario=shifted.scenario, progress=False,
              v_batt_v=shifted.v_batt)
    with contextlib.redirect_stdout(io.StringIO()):
        if shifted.reporter == "current":
            return report_current(shifted, log)
        if shifted.reporter == "fault":
            return report_fault(shifted, log)
        return report(shifted, log)


def main() -> int:
    wanted = sys.argv[1:] or list(TRACKING)
    cases = {c.key: c for c in build_cases()}
    for key in wanted:
        if key not in cases:
            raise SystemExit(f"no such case: {key}")
        if cases[key].reporter == "shading":
            # run_shifted does not pass the shaded array or the sweep interval.
            raise SystemExit(f"{key}: shading cases are not supported here")
        rows = [run_shifted(cases[key], off) for off in OFFSETS]
        print(f"\n{key}")
        for name in rows[0]:
            vals = [float(r[name]) for r in rows]
            print(f"  {name:<12} {min(vals):10.3f} to {max(vals):10.3f}"
                  f"   ({', '.join(f'{v:.3f}' for v in vals)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
