"""Small-signal model of the PDU v1 CV control loop.

Closes the last open quantitative item of the control column: the series
resistance of the inductor branch, R_L, which had been left pending on the
Wuerth WE-HCFT datasheet.

The averaged control-to-panel-voltage transfer function of the synchronous
buck, with the PV array modelled as a small-signal conductance g at the
operating point, is

              -[d0*V0 + iL0*(L*s + R_L)]
    P(s) = -----------------------------------------
           (Y(s) + g)*(L*s + R_L) + d0^2

where Y(s) is the input capacitor bank admittance, d0 = Vbus/V0 is the
operating duty cycle and iL0 = i_pv/d0 the mean inductor current.

The loop adds a pure integrator, a fixed notch, the panel voltage divider
pole and one control-cycle of transport delay.

Key results (see main):
  * R_L is the whole inductor branch, not the winding DCR alone:
    DCR at 80 C + output shunt + duty-weighted Rds_on + copper = 23.1 mOhm.
  * Loop gain decreases monotonically above crossover and never returns to
    0 dB. Worst case margin at the LC resonance is -7.7 dB.
  * The notch buys 21 dB at the MPP resonance but is insurance, not a
    requirement: margin without it is already 8.4 dB.
  * The input damper cuts plant peaking by 23 dB but leaves the loop margin
    unchanged. Its purpose is source-impedance interaction with the panel
    cable, not loop stability.
  * Fixed gain is adequate across the envelope. Settling exceeds the 10 ms
    P&O period only at low irradiance, where absolute energy is small.
"""

import numpy as np
from scipy import signal

# --------------------------------------------------------------------------
# Plant parameters
# --------------------------------------------------------------------------
L = 47e-6            # main inductor, Wuerth 7443783533470 [H]
CIN = 128e-6         # effective input bank: 3 x 39 uF OS-CON + derated MLCC [F]
VBUS = 24.0          # battery bus voltage [V]
TD = 100e-6          # one control cycle of transport delay [s]

# Panel voltage divider: 9.52 kOhm Thevenin with C27 = 10 nF.
# This pole was absent from earlier revisions of the model.
F_SENSOR = 1.0 / (2 * np.pi * 9520 * 10e-9)   # [Hz]

# Notch filter, fixed at the MPP resonance
NOTCH_F0 = 1040.0    # [Hz]
NOTCH_ZZ = 0.010     # zero damping
NOTCH_ZP = 0.20      # pole damping

# Input damper, fitted but not populated: C42 = 330 uF, R33 = 0.47 Ohm.
# Rd is the total branch resistance, R33 plus the 153 mOhm capacitor ESR.
DAMPER_CD = 330e-6   # [F]
DAMPER_RD = 0.623    # [Ohm]

# R_L budget at operating temperature [Ohm]
RL_TYP = 0.0146 + 0.0020 + 0.0045 + 0.0020   # 23.1 mOhm
RL_MIN = 0.0146 + 0.0020 + 0.0040 + 0.0010   # 21.6 mOhm
RL_MAX = 0.0160 + 0.0020 + 0.0050 + 0.0030   # 26.0 mOhm

# Operating points: (label, V_pv, i_pv, |dI/dV| of the array)
OPERATING_POINTS = [
    ("MPP",           48.0, 5.85, 0.1206),
    ("near Voc",      58.1, 3.00, 1.0000),
    ("low voltage",   36.5, 1.50, 0.0420),
    ("near Isc",      25.9, 6.20, 0.0050),
]

# Frequency grid used for all Bode evaluations
OMEGA = 2 * np.pi * np.logspace(0, 5, 400001)


# --------------------------------------------------------------------------
# Transfer functions
# --------------------------------------------------------------------------
def bank_admittance(s, rd=DAMPER_RD, cd=0.0):
    """Input capacitor bank admittance, optionally with the RC damper."""
    y = s * CIN
    if cd > 0:
        y = y + s * cd / (1.0 + s * rd * cd)
    return y


def plant(w, v0, ipv, g, rl, rd=DAMPER_RD, cd=0.0):
    """Control-to-panel-voltage transfer function, evaluated on jw."""
    d0 = VBUS / v0
    il0 = ipv / d0
    s = 1j * w
    num = -(d0 * v0 + il0 * (L * s + rl))
    den = (bank_admittance(s, rd, cd) + g) * (L * s + rl) + d0 ** 2
    return num / den


def notch(w):
    """Fixed notch centred on the MPP resonance."""
    s = 1j * w
    wn = 2 * np.pi * NOTCH_F0
    return (s ** 2 + 2 * NOTCH_ZZ * wn * s + wn ** 2) / \
           (s ** 2 + 2 * NOTCH_ZP * wn * s + wn ** 2)


def sensor(w):
    """Single pole introduced by the panel voltage divider RC."""
    return 1.0 / (1.0 + 1j * w / (2 * np.pi * F_SENSOR))


def loop_gain(w, v0, ipv, g, rl, ki, use_notch=True, use_sensor=True,
              use_delay=True, cd=0.0, rd=DAMPER_RD):
    """Open-loop gain of the CV loop. Sign is flipped because P(0) < 0."""
    lg = -ki / (1j * w) * plant(w, v0, ipv, g, rl, rd, cd)
    if use_notch:
        lg = lg * notch(w)
    if use_sensor:
        lg = lg * sensor(w)
    if use_delay:
        lg = lg * np.exp(-1j * w * TD)
    return lg


# --------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------
def margins(v0, ipv, g, rl, ki, **kwargs):
    """Return crossover frequency [Hz], phase margin [deg], the worst
    loop gain above crossover [dB] and the frequency at which it occurs."""
    lg = loop_gain(OMEGA, v0, ipv, g, rl, ki, **kwargs)
    mag = np.abs(lg)
    phase = np.unwrap(np.angle(lg))
    crossings = np.where(np.diff(np.sign(mag - 1.0)))[0]
    if len(crossings) == 0:
        return None
    k = crossings[0]
    fc = OMEGA[k] / (2 * np.pi)
    pm = 180 + np.degrees(phase[k])
    above = OMEGA > OMEGA[k] * 3
    gm = -20 * np.log10(mag[above].max())
    f_peak = OMEGA[above][np.argmax(mag[above])] / (2 * np.pi)
    return fc, pm, gm, f_peak


def loop_gain_at_resonance(v0, ipv, g, rl, ki, **kwargs):
    """Loop gain [dB] at the LC resonance of the operating point.

    The resonance moves with duty cycle as fn = d0 / (2*pi*sqrt(L*Cin)),
    which is why a fixed notch can only be centred on one operating point.
    """
    d0 = VBUS / v0
    fn = d0 / (2 * np.pi * np.sqrt(L * CIN))
    lg = loop_gain(OMEGA, v0, ipv, g, rl, ki, **kwargs)
    idx = np.argmin(np.abs(OMEGA - 2 * np.pi * fn))
    return fn, 20 * np.log10(np.abs(lg[idx]))


def plant_peaking(v0, ipv, g, rl, rd=DAMPER_RD, cd=0.0):
    """Plant resonant peak [dB] above its own DC gain."""
    p = plant(OMEGA, v0, ipv, g, rl, rd, cd)
    d0 = VBUS / v0
    il0 = ipv / d0
    dc = abs((d0 * v0 + il0 * rl) / (g * rl + d0 ** 2))
    return 20 * np.log10(np.abs(p).max() / dc)


def settling_time(v0, ipv, g, rl, ki, use_notch=True, use_sensor=True,
                  t_max=0.15, n=200000):
    """Closed-loop 2 % settling time [ms], computed in the time domain.

    The transport delay is omitted here because it is not rational; at the
    crossover frequencies involved its effect on settling is negligible.
    """
    d0 = VBUS / v0
    il0 = ipv / d0
    num = np.array([-il0 * L, -(d0 * v0 + il0 * rl)])
    den = np.array([L * CIN, CIN * rl + g * L, g * rl + d0 ** 2])

    n_ol = np.polymul([ki], num)
    d_ol = np.polymul([1, 0], den)
    if use_sensor:
        wp = 2 * np.pi * F_SENSOR
        n_ol = np.polymul(n_ol, [wp])
        d_ol = np.polymul(d_ol, [1, wp])
    if use_notch:
        wn = 2 * np.pi * NOTCH_F0
        n_ol = np.polymul(n_ol, [1, 2 * NOTCH_ZZ * wn, wn ** 2])
        d_ol = np.polymul(d_ol, [1, 2 * NOTCH_ZP * wn, wn ** 2])
    n_ol = -n_ol

    closed = signal.TransferFunction(n_ol, np.polyadd(d_ol, n_ol))
    t = np.linspace(0, t_max, n)
    _, y = signal.step(closed, T=t)
    outside = np.where(np.abs(y - y[-1]) > 0.02 * abs(y[-1]))[0]
    return (t[outside[-1]] if len(outside) else 0.0) * 1e3


def anchor_integrator_gain(fc_target=100.0):
    """Integrator gain that places the MPP crossover at fc_target [Hz]."""
    label, v0, ipv, g = OPERATING_POINTS[0]
    d0 = VBUS / v0
    il0 = ipv / d0
    dc = abs((d0 * v0 + il0 * RL_TYP) / (g * RL_TYP + d0 ** 2))
    return 2 * np.pi * fc_target / dc


# --------------------------------------------------------------------------
def main():
    ki = anchor_integrator_gain()

    print("=" * 74)
    print(f"R_L budget: {RL_MIN*1e3:.1f} / {RL_TYP*1e3:.1f} / "
          f"{RL_MAX*1e3:.1f} mOhm (min / typ / max)")
    print(f"Divider pole: {F_SENSOR:.0f} Hz")
    print(f"Fixed integrator gain KI = {ki:.3f} "
          f"(anchored at 100 Hz crossover, MPP)")
    print("=" * 74)

    print("\n[1] Plant peaking above DC gain, no damper [dB]")
    print(f"{'point':<14}{'11.8 mOhm':>11}{'23.1 mOhm':>11}{'26.0 mOhm':>11}")
    for label, v0, ipv, g in OPERATING_POINTS:
        print(f"{label:<14}"
              f"{plant_peaking(v0, ipv, g, 0.0118):11.1f}"
              f"{plant_peaking(v0, ipv, g, RL_TYP):11.1f}"
              f"{plant_peaking(v0, ipv, g, RL_MAX):11.1f}")

    print("\n[2] Full loop: notch + divider pole + transport delay")
    print(f"{'point':<14}{'fc [Hz]':>9}{'PM [deg]':>10}"
          f"{'fn [Hz]':>9}{'|L| at fn':>11}")
    for label, v0, ipv, g in OPERATING_POINTS:
        fc, pm, _, _ = margins(v0, ipv, g, RL_TYP, ki)
        fn, lg_fn = loop_gain_at_resonance(v0, ipv, g, RL_TYP, ki)
        print(f"{label:<14}{fc:9.1f}{pm:10.1f}{fn:9.0f}{lg_fn:11.1f}")

    print("\n[3] Notch contribution: |L| at the LC resonance [dB]")
    print(f"{'point':<14}{'without':>10}{'with':>10}{'gain':>8}")
    for label, v0, ipv, g in OPERATING_POINTS:
        _, without = loop_gain_at_resonance(v0, ipv, g, RL_TYP, ki,
                                            use_notch=False)
        _, with_notch = loop_gain_at_resonance(v0, ipv, g, RL_TYP, ki)
        print(f"{label:<14}{without:10.1f}{with_notch:10.1f}"
              f"{without - with_notch:8.1f}")

    print("\n[4] Input damper C42 + R33: plant peaking vs loop margin [dB]")
    print(f"{'point':<14}{'peak off':>10}{'peak on':>10}"
          f"{'margin off':>12}{'margin on':>11}")
    for label, v0, ipv, g in OPERATING_POINTS:
        p_off = plant_peaking(v0, ipv, g, RL_TYP)
        p_on = plant_peaking(v0, ipv, g, RL_TYP, cd=DAMPER_CD)
        m_off = margins(v0, ipv, g, RL_TYP, ki)[2]
        m_on = margins(v0, ipv, g, RL_TYP, ki, cd=DAMPER_CD)[2]
        print(f"{label:<14}{p_off:10.1f}{p_on:10.1f}{m_off:12.1f}{m_on:11.1f}")

    print("\n[5] Closed-loop 2 % settling vs the 10 ms P&O period")
    print(f"{'point':<14}{'fc [Hz]':>9}{'ts [ms]':>10}{'verdict':>10}")
    for label, v0, ipv, g in OPERATING_POINTS:
        fc = margins(v0, ipv, g, RL_TYP, ki)[0]
        ts = settling_time(v0, ipv, g, RL_TYP, ki)
        print(f"{label:<14}{fc:9.1f}{ts:10.1f}"
              f"{('ok' if ts < 10 else 'exceeds'):>10}")


if __name__ == "__main__":
    main()
