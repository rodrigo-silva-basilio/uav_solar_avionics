#!/usr/bin/env python3
"""Drive firmware/bringup/bench.c over SWD, with no UART.

Reads and writes the firmware's g_cmd and g_out structures through OpenOCD
while the core keeps running. Addresses come from the ELF, so a rebuild
never leaves a stale address behind.

Run from firmware/:

    python3 tools/bench.py status          one reading
    python3 tools/bench.py watch           a reading every second, Ctrl-C to stop
    python3 tools/bench.py duty 100        command 10.0 % (permille, max 600)
    python3 tools/bench.py on              arm and start switching
    python3 tools/bench.py off             stop switching
    python3 tools/bench.py clear           clear a latched trip
"""
import pathlib
import re
import subprocess
import sys
import time

ELF = pathlib.Path("build/bench.elf")
OCD = ["openocd", "-f", "interface/stlink.cfg", "-f", "target/stm32g4x.cfg"]
MAGIC = 0xBE7C0001

CMD_FIELDS = ["magic", "duty_permille", "enable", "clear_trip"]
OUT_FIELDS = ["publish_count", "v_pv_mv", "i_pv_ma", "v_bus_mv", "i_out_ma",
              "t_ind_mc", "pgood", "fault", "pwm_on",
              "duty_applied_permille", "trip", "idcode", "overruns"]
SIGNED = {"v_pv_mv", "i_pv_ma", "v_bus_mv", "i_out_ma", "t_ind_mc"}
TRIPS = {0: "none", 1: "HW FAULT (COMP1)", 2: "V_PV > 32 V (reverse boost?)",
         3: "I_OUT > 3 A", 4: "I_PV > 1 A",
         5: "REFUSED: voltage on J5 (V_BUS > 2 V)",
         6: "REFUSED: magic word missing"}


def symbol(name):
    out = subprocess.run(["arm-none-eabi-nm", str(ELF)], capture_output=True,
                         text=True, check=True).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] == name:
            return int(parts[0], 16)
    sys.exit(f"symbol {name} not found in {ELF}; build TARGET=bench first")


def ocd(*cmds):
    args = list(OCD) + ["-c", "init"]
    for c in cmds:
        args += ["-c", c]
    args += ["-c", "shutdown"]
    r = subprocess.run(args, capture_output=True, text=True)
    text = r.stdout + r.stderr
    if "Error" in text and "mdw" not in " ".join(cmds):
        print(text.strip().splitlines()[-1])
    return text


def read_words(addr, n):
    text = ocd(f"mdw 0x{addr:08x} {n}")
    words = []
    for line in text.splitlines():
        m = re.match(r"^0x[0-9a-fA-F]+:\s+(.*)$", line.strip())
        if m:
            words += [int(w, 16) for w in m.group(1).split()]
    if len(words) < n:
        sys.exit("could not read the target:\n" + text.strip())
    return words[:n]


def write_field(name, value):
    base = symbol("g_cmd")
    off = 4 * CMD_FIELDS.index(name)
    ocd(f"mww 0x{base + off:08x} 0x{value & 0xFFFFFFFF:08x}")


def status():
    w = read_words(symbol("g_out"), len(OUT_FIELDS))
    d = {}
    for name, v in zip(OUT_FIELDS, w):
        d[name] = v - (1 << 32) if (name in SIGNED and v & 0x80000000) else v
    idc = d["idcode"]
    print(f"V_PV {d['v_pv_mv']/1000:7.3f} V  I_PV {d['i_pv_ma']/1000:6.3f} A  "
          f"V_BUS {d['v_bus_mv']/1000:7.3f} V  I_OUT {d['i_out_ma']/1000:6.3f} A  "
          f"T {d['t_ind_mc']/1000:6.1f} C")
    print(f"PGOOD {d['pgood']}  FAULT {d['fault']}  PWM {d['pwm_on']}  "
          f"duty {d['duty_applied_permille']/10:5.1f} %  "
          f"trip: {TRIPS.get(d['trip'], d['trip'])}")
    print(f"IDCODE 0x{idc:08x} (REV 0x{idc >> 16:04x}, DEV 0x{idc & 0xFFF:03x})  "
          f"overruns {d['overruns']}  alive {d['publish_count']}")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "status":
        status()
    elif cmd == "watch":
        try:
            while True:
                status()
                print("-" * 72)
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
    elif cmd == "duty":
        permille = int(sys.argv[2])
        if not 0 <= permille <= 600:
            sys.exit("duty is in permille, 0 to 600")
        write_field("duty_permille", permille)
        print(f"duty command {permille / 10:.1f} %")
    elif cmd == "on":
        write_field("magic", MAGIC)
        write_field("enable", 1)
        print("enable requested; check 'trip' in status")
    elif cmd == "off":
        write_field("enable", 0)
        print("switching stopped")
    elif cmd == "clear":
        write_field("clear_trip", 1)
        print("trip cleared")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
