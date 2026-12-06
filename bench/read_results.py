"""Program, run and read the control_step benchmark in one OpenOCD session.

One session because reconnecting to a running target through the ST-LINK/V3
in hla_swd mode fails with "init mode failed", which looks like a bricked
part.

OpenOCD notes:
  - reset_config srst_only srst_nogate connect_assert_srst: the Nucleo wires
    NRST to the ST-LINK, but the target default is reset_config none.
    srst_nogate keeps debug access during reset so that the core can be
    caught before it runs.
  - mdw output does not reach the captured stdout. Values are read with mrw
    and echo instead.
  - target/stm32g4x.cfg raises the adapter speed during examine, and the
    speed is set again afterwards.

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
        # Background polling fails across the switch to 170 MHz ("jtag
        # status contains invalid mode value") and the halt never comes.
        # Polling is therefore off while the benchmark runs.
        "poll off; "
        "resume; "
        # About two seconds of startup delay. The measurement itself takes
        # microseconds.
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
            f" ({STAGES.get(stage, 'unknown')}).")

    worst = v["g_cycles_max"]
    print(f"\n  build            {elf.name}")
    print(f"  stage            {stage} ({STAGES.get(stage, 'unknown')})")
    print(f"  FPU access bits  {v['g_fpu_enabled']:#x}"
          f"  {'(full)' if v['g_fpu_enabled'] == 0xF else '(NOT ENABLED)'}")
    # Written by bench.c after the clock switch, not measured.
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

    # Only control_step is measured. Interrupt entry and exit, the ADC read
    # and the timer write add hundreds of cycles. Under a tenth of the period
    # is therefore conclusive, and over a third is not.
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
