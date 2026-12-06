"""HISTORICAL: written during component selection, before the final board. The
defaults use a 7.3 A operating point and a 1 uF bootstrap later replaced by
100 nF, and the output does not verify the built converter. See
tools/check_constants.py and chapter 4 of the report for that.

Sizing of the buck input bank, output bank and bootstrap capacitor from the
operating point and ripple targets.

Since the input RMS current I_out*sqrt(D(1-D)) peaks at D = 0.5 (48 V to
24 V), the input bank is sized by ripple-current rating first and capacitance
second.
"""

from __future__ import annotations

import argparse
import math


def size(v_in: float, v_out: float, i_out: float, f_sw: float,
         ripple_pp: float, dv_out_max: float, dv_in_max: float,
         qg_nC: float, dv_boot: float) -> dict:
    d = v_out / v_in

    # Output bank
    # Split the output ripple budget: half to the capacitive term, half to ESR.
    dv_cap = dv_out_max / 2
    dv_esr = dv_out_max / 2
    c_out = ripple_pp / (8 * f_sw * dv_cap)
    esr_out_max = dv_esr / ripple_pp
    # RMS through the output caps is the triangular inductor ripple.
    i_rms_out = ripple_pp / (2 * math.sqrt(3))

    # Input bank
    i_rms_in = i_out * math.sqrt(d * (1 - d))
    c_in = i_out * d * (1 - d) / (f_sw * dv_in_max)

    # Bootstrap
    # Refresh every cycle, keeping the droop under dv_boot while supplying Qg.
    c_boot = (qg_nC * 1e-9) / dv_boot

    return {
        "d": d,
        "c_out_uF": c_out * 1e6, "esr_out_max_mohm": esr_out_max * 1e3,
        "i_rms_out_A": i_rms_out,
        "c_in_uF": c_in * 1e6, "i_rms_in_A": i_rms_in,
        "c_boot_uF": c_boot * 1e6,
    }


def report(r: dict, args) -> None:
    print(f"=== BUCK CAPACITOR SIZING  (D = {r['d']:.2f}) ===")
    print(f"operating point: {args.v_in:g}->{args.v_out:g} V, {args.i_out:g} A, "
          f"{args.f_sw/1e3:g} kHz, ripple {args.ripple_pp:g} App")
    print()
    print(f"OUTPUT bank (target dV <= {args.dv_out*1e3:g} mV):")
    print(f"  C_out  >= {r['c_out_uF']:.1f} uF   "
          f"(effective, at DC bias -- see note)")
    print(f"  ESR    <= {r['esr_out_max_mohm']:.1f} mohm total")
    print(f"  I_rms  =  {r['i_rms_out_A']:.2f} A  (mild)")
    print()
    print(f"INPUT bank (target dV <= {args.dv_in*1e3:g} mV):")
    print(f"  C_in   >= {r['c_in_uF']:.1f} uF   (effective)")
    print(f"  I_rms  =  {r['i_rms_in_A']:.2f} A  <-- SIZES THE BANK. D=0.5 is the")
    print("            worst case for input RMS; rate the bank for this current")
    print("            at 100 kHz with margin, capacitance follows.")
    print()
    print(f"BOOTSTRAP: C_boot >= {r['c_boot_uF']:.2f} uF for dV <= "
          f"{args.dv_boot*1e3:g} mV at Qg = {args.qg:g} nC -> use 1 uF/25 V X7R "
          f"(standard choice, well above minimum).")
    print()
    print("Note on ceramics: X7R loses 40-70% of nominal C under DC bias. The")
    print("figures above are EFFECTIVE requirements; pick nominal values 2-3x")
    print("higher or check the bias curve of the chosen part. Mix: bulk")
    print("(polymer/electrolytic) for capacitance + ceramics for HF bypass.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Size buck input/output/bootstrap caps.")
    ap.add_argument("--v-in", type=float, default=48.0)
    ap.add_argument("--v-out", type=float, default=24.0)
    ap.add_argument("--i-out", type=float, default=7.3)
    ap.add_argument("--f-sw", type=float, default=100e3)
    ap.add_argument("--ripple-pp", type=float, default=2.2,
                    help="inductor current ripple, A peak-to-peak")
    ap.add_argument("--dv-out", type=float, default=0.24,
                    help="output voltage ripple budget [V] (1%% of 24 V)")
    ap.add_argument("--dv-in", type=float, default=0.48,
                    help="input voltage ripple budget [V] (1%% of 48 V)")
    ap.add_argument("--qg", type=float, default=58.0,
                    help="high-side gate charge [nC] (ISC027N10NM6)")
    ap.add_argument("--dv-boot", type=float, default=0.1,
                    help="allowed bootstrap droop per cycle [V]")
    args = ap.parse_args()

    r = size(args.v_in, args.v_out, args.i_out, args.f_sw, args.ripple_pp,
             args.dv_out, args.dv_in, args.qg, args.dv_boot)
    report(r, args)


if __name__ == "__main__":
    main()
