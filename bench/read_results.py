"""Program, run and read the benchmark in a single OpenOCD session.

Everything here is one session on purpose. Flashing in one and reconnecting
in another means attaching to a target already running, which the ST-LINK/V3
in hla_swd mode cannot reset on its own: the attempt fails with "init mode
failed" and looks exactly like a bricked part.

Three OpenOCD details that each cost an evening:

  reset_config srst_only srst_nogate connect_assert_srst is what makes the
  connection reliable. The Nucleo wires NRST to the ST-LINK but OpenOCD's
  default for this target is reset_config none, so it never uses it.
  srst_nogate declares that reset does not cut debug access, which is the
  part that lets the core be caught before it runs.

  mdw writes to a channel subprocess capture does not see. Values come back
  through mrw and echo instead.

  target/stm32g4x.cfg raises the adapter speed during examine, so the speed
  has to be set again afterwards rather than only before init.

    python3 read_results.py bench_hard.elf
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

CONTROL_PERIOD_S = 100e-6
SYSCLK_HZ = 170_000_000
BUDGET_CYCLES = int(CONTROL_PERIOD_S * SYSCLK_HZ)
ADAPTER_KHZ = 480

STAGES = {
    1: "entered main, clock untouched",
    2: "finished the startup delay",
    3: "voltage scaling and boost set",
    4: "flash wait states set",
    5: "HSI16 ready",
    6: "PLL locked",
    7: "switched to 170 MHz",
    8: "measurement complete",
    9: "clocked back down to HSI16",
}

WANTED = ["g_stage", "g_magic", "g_sysclk_hz", "g_cycles_min", "g_cycles_med",
          "g_cycles_max", "g_cycles_first", "g_overhead", "g_fpu_enabled"]


def symbol_addresses(elf: Path) -> dict[str, int]:
    out = subprocess.run(["arm-none-eabi-nm", str(elf)],
                         capture_output=True, text=True, check=True).stdout
    found = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] in WANTED:
            found[parts[2]] = int(parts[0], 16)
    missing = set(WANTED) - set(found)
    if missing:
        raise SystemExit(f"symbols not in {elf}: {sorted(missing)}")
    return found


def program_run_read(elf: Path, addrs: dict[str, int]) -> dict[str, int]:
    reads = "; ".join(
        f'echo "RESULT {name} [format %08X [mrw 0x{a:08x}]]"'
        for name, a in addrs.items())
    script = (
        f"program {elf} verify; "
        f"adapter speed {ADAPTER_KHZ}; "
        "reset halt; "
        # OpenOCD polls the target in the background while it waits, and
        # that poll fails across the switch to 170 MHz: the session then
        # spends a minute retrying with "jtag status contains invalid mode
        # value" and never reaches the halt. Nothing needs watching while
        # the benchmark runs, so the polling is simply turned off.
        "poll off; "
        "resume; "
        # The startup delay is about two seconds; the measurement itself is
        # microseconds. Four seconds covers both with room to spare.
        "sleep 4000; "
        "poll on; "
        "halt; "
        f"{reads}; "
        "shutdown")
    proc = subprocess.run(
        ["openocd", "-f", "interface/stlink.cfg", "-f", "target/stm32g4x.cfg",
         "-c", f"adapter speed {ADAPTER_KHZ}",
         "-c", "reset_config srst_only srst_nogate connect_assert_srst",
         "-c", script],
        capture_output=True, text=True)
    blob = proc.stdout + proc.stderr
    values = {}
    for name in addrs:
        m = re.search(rf"RESULT {name} ([0-9A-Fa-f]{{8}})", blob)
        if not m:
            raise SystemExit(f"no reading for {name}\n\n{blob}")
        values[name] = int(m.group(1), 16)
    return values


def main() -> int:
    elf = Path(sys.argv[1] if len(sys.argv) > 1 else "bench_hard.elf")
    if not elf.exists():
        raise SystemExit(f"{elf} not built. Run: make")
    v = program_run_read(elf, symbol_addresses(elf))

    stage = v["g_stage"]
    if v["g_magic"] != 0xB0000000:
        raise SystemExit(
            f"the benchmark did not finish. Last stage reached: {stage}"
            f" ({STAGES.get(stage, 'unknown')}). The stage says which wait"
            " loop it is sitting in, so this does not need guessing.")

    worst = v["g_cycles_max"]
    print(f"\n  build            {elf.name}")
    print(f"  stage            {stage} ({STAGES.get(stage, 'unknown')})")
    print(f"  FPU access bits  {v['g_fpu_enabled']:#x}"
          f"  {'(full)' if v['g_fpu_enabled'] == 0xF else '(NOT ENABLED)'}")
    # Written by bench.c once the switch completes, not measured: it
    # confirms the code reached that point, not the frequency.
    print(f"  SYSCLK set to    {v['g_sysclk_hz'] / 1e6:.0f} MHz")
    print(f"  measurement cost {v['g_overhead']} cycles, subtracted")
    print()
    print(f"  control_step     min {v['g_cycles_min']}, "
          f"median {v['g_cycles_med']}, max {worst} cycles")
    print(f"  first call       {v['g_cycles_first']} cycles (cold I-cache)")
    print(f"  worst case       {1e6 * worst / SYSCLK_HZ:.2f} us of the "
          f"{1e6 * CONTROL_PERIOD_S:.0f} us period")
    print(f"  budget used      {100.0 * worst / BUDGET_CYCLES:.2f}% "
          f"({worst} of {BUDGET_CYCLES} cycles)")
    print()

    # The measurement covers control_step alone. The interrupt around it adds
    # entry and exit, register save and restore, the ADC read and the timer
    # write. Those are hundreds of cycles, not thousands, so a control_step
    # under a tenth of the period settles the question and one over a third
    # does not.
    frac = worst / BUDGET_CYCLES
    if frac < 0.10:
        print("  -> Settled. control_step is under a tenth of the period, so")
        print("     interrupt entry, the ADC read and the timer write cannot")
        print("     plausibly close the gap. No architectural change needed.")
    elif frac < 0.33:
        print("  -> Fits, with less room than is comfortable. Measure the")
        print("     whole interrupt on the board before relying on it.")
    else:
        print("  -> Does not settle the question. The rest of the interrupt")
        print("     is not free, and this leaves too little for it. Check the")
        print("     float ABI first, then the notch implementation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
