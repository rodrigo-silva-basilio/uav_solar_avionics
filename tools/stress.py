"""Stress the lower duty clamp with sensor noise and an irradiance drop.

Uses the cold_start model, with Gaussian noise (in ADC LSB) added to the
measured V_pv and V_bus that the clamp and the voltage loop see.
V8: noise against clamp margin at 1000 W/m2. V9: a step from 1000 to
100 W/m2 at 0.3 s.

    python tools/stress.py
"""
import random

try:
    from tools import cold_start as cs
except ImportError:   # run from inside tools/
    import cold_start as cs

# One ADC LSB referred to the input, through the params.h dividers.
lsb_pv = (3.3/4096)/0.0476
lsb_bus = (3.3/4096)/0.0833


def run(margin, g0, g1=None, t_switch=None, noise_lsb=0.0, seconds=0.6, seed=0):
    """Cold start at g0, optionally stepping to g1 at t_switch.

    Returns (final capture, min i_L, max i_L), the extremes taken after the
    first 50 ms. The control step is cold_start.Controller.step with noise
    on the two voltage measurements. i_out is taken as exact.
    """
    rnd = random.Random(seed)
    _, vmpp = cs.array_mpp(g0)
    v_pv = cs.open_circuit_voltage(g0)
    i_l = 0.0
    ctrl = cs.Controller(cs.KI_CC, margin)
    dt = cs.TD / cs.SUBSTEPS
    n = int(seconds / cs.TD)
    i_min, i_max, g = 1e9, -1e9, g0
    for k in range(n):
        if t_switch and k * cs.TD >= t_switch and g != g1:
            g = g1
            _, vmpp = cs.array_mpp(g1)
        vm = max(v_pv + rnd.gauss(0, noise_lsb) * lsb_pv, 1.0)
        vb = cs.VBUS + rnd.gauss(0, noise_lsb) * lsb_bus
        ctrl.d_min = min(max(vb / vm + margin, 0.0), cs.D_MAX)
        ctrl.integ_cv += cs.KI_CV * cs.TD * (vm - vmpp)
        ctrl.integ_cc += cs.KI_CC * cs.TD * (cs.I_LIMIT - max(i_l, 0.0))
        d = min(ctrl.integ_cv, ctrl.integ_cc)
        d = min(max(d, ctrl.d_min), cs.D_MAX)
        c = d + cs.AW_MARGIN
        ctrl.integ_cv = min(ctrl.integ_cv, c)
        ctrl.integ_cc = min(ctrl.integ_cc, c)
        for _ in range(cs.SUBSTEPS):
            v_pv += (cs.array_current(v_pv, g) - d * i_l) / cs.CIN * dt
            i_l += (d * v_pv - cs.VBUS - cs.RL * i_l) / cs.L * dt
        if k * cs.TD > 0.05:
            i_min, i_max = min(i_min, i_l), max(i_max, i_l)
    p, _ = cs.array_mpp(g)
    return v_pv * cs.array_current(v_pv, g) / p, i_min, i_max


print("=" * 72)
print("V8. REALISTIC NOISE, not only quantisation")
print("=" * 72)
print(f"  {'noise':>10}{'margin':>9}{'capture':>10}{'i_L min':>11}{'reverse':>10}")
print("  " + "-" * 50)
for nl in (0.0, 1.0, 3.0, 10.0, 30.0):
    for m in (0.0, 0.002):
        c, imin, _ = run(m, 1000.0, noise_lsb=nl)
        flag = "YES" if imin < -0.1 else "no"
        print(f"  {nl:>7.0f}LSB{m:>12.4f}{100*c:>9.1f}%{imin:>10.2f} A{flag:>10}")

print()
print("=" * 72)
print("V9. IRRADIANCE STEP, 1000 -> 100 W/m2 at 0.3 s")
print("=" * 72)
print(f"  {'margin':>9}{'final capture':>15}{'i_L min':>11}{'i_L max':>11}")
print("  " + "-" * 46)
for m in (0.0, 0.001, 0.002, 0.005, 0.01):
    c, imin, imax = run(m, 1000.0, g1=100.0, t_switch=0.3, seconds=0.8)
    print(f"  {m:>9.4f}{100*c:>14.1f}%{imin:>10.2f} A{imax:>10.2f} A")
