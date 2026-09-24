"""Round-trip a frame through the firmware to confirm both sides agree.

The layouts are declared twice, in C and in Python, which is the kind of
duplication that fails quietly: a padding byte on one side shifts every field
after it, and the result reads as a plant behaving impossibly rather than as
a framing error.

This drives the real binary rather than checking struct sizes, so it catches
alignment, endianness and field order together.

    python -m src.hitl.test_protocol
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from src.hitl.protocol import RX_SIZE, TX_SIZE, pack_measurements, unpack_reply

# The supervisor runs at 10 Hz against a 100 us control period, so it acts
# once per thousand frames. Nothing in the state machine can be observed in
# fewer, and the panel-absent hold of five seconds takes fifty supervisor
# calls, which is fifty-one thousand frames counting precharge. That is the
# price of lock step: with no wall clock, simulated seconds cost frames.
SUPERVISOR_EVERY = 1000
ABSENT_FRAMES = 50 * SUPERVISOR_EVERY

BINARY = Path(os.environ.get("PDU_HITL_BIN", "/tmp/pdu_hitl"))
failures = 0


def check(condition: bool, what: str) -> None:
    global failures
    print(f"  {what:<56} {'ok' if condition else 'FAIL'}")
    failures += not condition


def exchange(frames: list[bytes]) -> list:
    """Send frames, collect replies, and surface anything on stderr."""
    proc = subprocess.run([str(BINARY)], input=b"".join(frames),
                          capture_output=True, timeout=10)
    if proc.stderr:
        print(f"    firmware stderr: {proc.stderr.decode().strip()}")
    raw = proc.stdout
    if len(raw) % TX_SIZE:
        raise ValueError(f"{len(raw)} bytes back, not a whole number of frames")
    return [unpack_reply(raw[i:i + TX_SIZE])
            for i in range(0, len(raw), TX_SIZE)]


def test_one_frame_gets_one_reply() -> None:
    print("framing")
    replies = exchange([pack_measurements(0, 48.0, 5.85, 24.0, 6.1, 40.0)])
    check(len(replies) == 1, "one frame in, one frame out")
    check(replies[0].seq == 0, "sequence number echoes")
    check(0.0 <= replies[0].duty <= 1.0, "duty is in range")


def test_sequence_is_tracked() -> None:
    print("sequencing")
    frames = [pack_measurements(n, 48.0, 5.85, 24.0, 6.1, 40.0)
              for n in range(20)]
    replies = exchange(frames)
    check(len(replies) == 20, "every frame answered")
    check([r.seq for r in replies] == list(range(20)), "in order")


def test_supervisor_reaches_running() -> None:
    """Sunlit measurements should walk the state machine up to running."""
    print("state machine")
    frames = [pack_measurements(n, 48.0, 5.85, 24.0, 6.1, 40.0)
              for n in range(4 * SUPERVISOR_EVERY)]
    replies = exchange(frames)
    phases = {r.phase_name for r in replies}
    check("running" in phases, f"reaches running (saw {sorted(phases)})")
    check(replies[-1].phase_name == "running", "and stays there")


def test_darkness_stops_the_stage() -> None:
    """Below the panel-absent thresholds the converter should shut down."""
    print("panel detection")  # takes ~55k frames; see SUPERVISOR_EVERY
    lit = 3 * SUPERVISOR_EVERY
    frames = [pack_measurements(n, 48.0, 5.85, 24.0, 6.1, 40.0)
              for n in range(lit)]
    frames += [pack_measurements(lit + n, 23.0, 0.0, 24.0, 0.0, 20.0)
               for n in range(ABSENT_FRAMES + 2 * SUPERVISOR_EVERY)]
    replies = exchange(frames)
    check(replies[-1].phase_name == "stop", "stops once darkness persists")
    check(replies[-1].duty == 0.0, "and reports zero duty to the model")


def test_cold_start_sits_on_the_lower_limit() -> None:
    """From a zeroed integrator, V_bus/V_pv binds before the loop has any
    authority, which is why the flag exists."""
    print("cold start")
    frames = [pack_measurements(n, 48.0, 5.85, 24.0, 6.1, 40.0)
              for n in range(4 * SUPERVISOR_EVERY)]
    replies = exchange(frames)
    running = [r for r in replies if r.phase_name == "running"]
    check(bool(running), "gets past precharge")
    check(any("at_d_min" in r.flag_names() for r in running),
          "reports sitting on the lower duty limit")


def test_bad_checksum_is_ignored() -> None:
    print("corruption")
    good = pack_measurements(0, 48.0, 5.85, 24.0, 6.1, 40.0)
    bad = bytearray(good)
    bad[-1] ^= 0xFF
    replies = exchange([bytes(bad), pack_measurements(1, 48.0, 5.85, 24.0, 6.1, 40.0)])
    check(len(replies) == 1, "corrupt frame produces no reply")
    check(replies and replies[0].seq == 1, "the following good frame is answered")


def main() -> int:
    if not BINARY.exists():
        print(f"{BINARY} not built", file=sys.stderr)
        return 2
    print(f"rx {RX_SIZE} bytes, tx {TX_SIZE} bytes\n")
    test_one_frame_gets_one_reply()
    test_sequence_is_tracked()
    test_supervisor_reaches_running()
    test_darkness_stops_the_stage()
    test_cold_start_sits_on_the_lower_limit()
    test_bad_checksum_is_ignored()
    print(f"\n{'FAILURES PRESENT' if failures else 'all checks passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
