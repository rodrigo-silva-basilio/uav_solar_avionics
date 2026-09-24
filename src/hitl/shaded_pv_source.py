"""The array under non-uniform illumination, for the HITL plant.

Why this exists
    pv_source models one uniform string, which has a single maximum and is
    the right model for every case in the matrix except (c). Under partial
    shading the bypass diodes put steps in the I-V curve and therefore
    several maxima in the P-V curve, and perturb and observe climbs the
    nearest hill rather than the highest one.

    pdu_shading already answers what the curve looks like and where a P&O
    run on a static curve settles. What it cannot answer is what the
    firmware does, because it runs its own idealised tracker rather than
    the compiled one. This class is the bridge: the same cell model and the
    same bypass topology, presented through the interface the plant
    integrates against.

What is shared, and what is not
    The fitted single-diode cell model comes from pdu_shading, imported
    rather than restated, so there is one cell model in the project. The
    temperature shift is applied here the same way pv_source applies it,
    on both the current and the voltage path through one property, because
    an earlier version of pv_source corrected only one and the reference
    peak stopped agreeing with the curve the plant presented.

Limitation, declared
    Reverse breakdown of a shaded cell is not modelled, in line with
    pdu_shading. The bypass diode exists to keep the array out of that
    region and the model assumes it succeeds.
"""
from __future__ import annotations

import numpy as np

from src.analysis.pdu_shading import (CELL_ISC, I_SAT, N_CELLS, N_IDEALITY,
                                      N_PANELS, VT, V_BYPASS,
                                      cell_irradiance, make_groups,
                                      panel_irradiance)
from src.hitl.pv_source import DV_DT_V_PER_C, STC_IRRADIANCE, STC_TEMP_C


class ShadedPvArray:
    """N cells in series under a per-cell illumination profile.

    `irradiance` scales the whole profile, so a scenario can move a cloud
    across a wing that is already non-uniform. `profile` carries the shape
    and is normalised to a peak of one, which keeps the two independent:
    changing the shading pattern does not silently change the light level.
    """

    SWEEP_POINTS = 4000

    def __init__(self, profile: np.ndarray | None = None,
                 n_groups: int = 2,
                 irradiance: float = STC_IRRADIANCE,
                 temperature_c: float = STC_TEMP_C) -> None:
        if profile is None:
            profile = np.ones(N_CELLS)
        profile = np.asarray(profile, dtype=float)
        if profile.size != N_CELLS:
            raise ValueError(f"profile must have {N_CELLS} entries, "
                             f"got {profile.size}")
        peak = float(profile.max())
        self._profile = profile / peak if peak > 0.0 else profile
        self.n_cells = N_CELLS
        self.n_groups = n_groups
        self._groups = make_groups(n_groups)
        self.irradiance = irradiance
        self.temperature_c = temperature_c
        self._cache_key: tuple | None = None
        self._v: np.ndarray | None = None
        self._i: np.ndarray | None = None

    # -- shared with pv_source ---------------------------------------------
    @property
    def _v_shift(self) -> float:
        return DV_DT_V_PER_C * (self.temperature_c - STC_TEMP_C)

    @property
    def photocurrent(self) -> float:
        """Short-circuit current of the brightest cell [A].

        The string cannot deliver this: it is limited by its worst cell in
        each group, or by whatever survives the bypass. It is here because
        the interface calls for it and because it is the right upper bound
        for a current sweep.
        """
        return CELL_ISC * self.irradiance / STC_IRRADIANCE

    # -- the curve ---------------------------------------------------------
    def _build(self) -> None:
        iph = self._profile * CELL_ISC * self.irradiance / STC_IRRADIANCE
        i_max = float(iph.max())
        if i_max <= 0.0:
            self._i = np.array([0.0, 1.0])
            self._v = np.array([0.0, 0.0])
            return

        currents = np.linspace(0.0, i_max * 0.99999, self.SWEEP_POINTS)
        arg = (iph[None, :] - currents[:, None]) / I_SAT + 1.0
        v_cells = np.where(arg > 1e-12,
                           N_IDEALITY * VT * np.log(np.maximum(arg, 1e-300)),
                           -np.inf)
        v_cells = v_cells + self._v_shift

        voltages = np.zeros(self.SWEEP_POINTS)
        for grp in self._groups:
            # A group whose weakest cell cannot carry the string current is
            # bypassed and clamped at the diode drop.
            bypassed = currents >= float(iph[grp].min())
            voltages += np.where(bypassed, -V_BYPASS,
                                 v_cells[:, grp].sum(axis=1))

        self._i = currents
        self._v = voltages

    def _index(self) -> None:
        """Derived lookups, once per curve rather than once per call.

        current() runs forty times a frame (four RK4 stages, ten substeps),
        and it used to argsort the 4000-point curve and scan it for its
        extremes on every call. The values are identical; only the work
        moved.
        """
        v, i = self._v, self._i
        order = np.argsort(v)
        self._v_sorted = v[order]
        self._i_sorted = i[order]
        self._k_oc = int(np.argmax(v))
        self._v_oc = float(v[self._k_oc])
        self._v_min = float(v.min())
        self._i_at_v_min = float(i[int(np.argmin(v))])

    def _curve(self) -> tuple[np.ndarray, np.ndarray]:
        key = (self.irradiance, self.temperature_c, self.n_groups)
        if key != self._cache_key:
            self._build()
            self._index()
            self._cache_key = key
        return self._v, self._i

    # -- the PvArray interface ---------------------------------------------
    def current(self, v_terminal: float) -> float:
        """Array current [A] at a terminal voltage [V].

        Interpolated on the sampled curve rather than solved, because with
        bypass diodes the curve is piecewise and has no closed inverse.

        Bounded past open circuit for the same reason pv_source is: the
        plant transiently visits voltages the array cannot hold, and the
        integrator crossing that region needs a monotonic function rather
        than an exponential running away. Ten times the short-circuit
        current is a numerical guard, not a model of forward conduction.
        """
        v, i = self._curve()
        floor = -10.0 * self.photocurrent
        v_oc = self._v_oc
        if v_terminal >= v_oc:
            # Past open circuit the diode conducts hard and the current runs
            # away exponentially. The plant transiently visits voltages the
            # array cannot hold, so this follows pv_source rather than
            # extrapolating the local slope: a slope taken from a curve that
            # is already flat near Voc gives a weak reverse current, which
            # does not oppose the input capacitor charging and lets v_pv run
            # to hundreds of volts. Same numerical guard, same floor.
            #
            # The exponential is per group, since a bypassed group clamps at
            # the diode drop and does not conduct in reverse; using the
            # brightest group is the conservative choice.
            # The curve is sampled in increasing current, so open circuit
            # is at index 0 and not at the end: i[-1] is near Isc. Taking
            # the wrong end left the current pinned at +Isc above Voc, which
            # is the array delivering power it does not have.
            k_oc = self._k_oc
            excess = (v_terminal - v_oc) / self.n_cells
            arg = excess / (N_IDEALITY * VT)
            if arg > 30.0:
                return floor
            out = float(i[k_oc]) - I_SAT * (np.exp(arg) - 1.0)
            return out if out > floor else floor
        if v_terminal <= self._v_min:
            # Below the sampled range the string is effectively shorted, so
            # the current is the one at minimum voltage. Held rather than
            # extrapolated: nothing in the converter goes there, and a
            # monotonic constant is what an integrator crossing needs.
            return self._i_at_v_min
        return float(np.interp(v_terminal, self._v_sorted, self._i_sorted))

    def voltage(self, i_terminal: float) -> float:
        """Array voltage [V] at a given current, for reference curves."""
        v, i = self._curve()
        if i_terminal <= 0.0:
            return float(v[0])
        if i_terminal >= float(i[-1]):
            return 0.0
        return float(np.interp(i_terminal, i, v))

    def maximum_power(self, n_points: int | None = None) -> tuple[float, float]:
        """Global peak power [W] and the voltage it occurs at [V].

        The global one, deliberately. This is the denominator the tracker is
        scored against, and the whole question case (c) asks is whether the
        firmware settles somewhere else.
        """
        v, i = self._curve()
        p = v * i
        k = int(np.argmax(p))
        return float(p[k]), float(v[k])

    # -- for reporting -----------------------------------------------------
    def local_maxima(self, min_prominence_w: float = 1.0) -> list[tuple]:
        """Peaks in the P-V curve, as (voltage, power), brightest last.

        What makes case (c) a case is that there is more than one. Reporting
        them lets the run say which one the firmware found rather than only
        how much it lost.
        """
        v, i = self._curve()
        p = v * i
        order = np.argsort(v)
        vs, ps = v[order], p[order]
        peaks = []
        for k in range(1, len(ps) - 1):
            if ps[k] >= ps[k - 1] and ps[k] > ps[k + 1]:
                if not peaks or abs(vs[k] - peaks[-1][0]) > 1.0:
                    peaks.append((float(vs[k]), float(ps[k])))
        return [q for q in peaks if q[1] >= min_prominence_w]


def rolled(roll_deg: float, sun_zenith_deg: float = 60.0,
           n_groups: int = 2, **kw) -> ShadedPvArray:
    """The array during a roll, through the dihedral of the outer panels."""
    levels = panel_irradiance(roll_deg, sun_zenith_deg)
    return ShadedPvArray(cell_irradiance(levels), n_groups=n_groups, **kw)


def panel_shade(levels, n_groups: int = 2, **kw) -> ShadedPvArray:
    """Explicit per-panel illumination, e.g. [1.0, 1.0, 0.2]."""
    levels = np.asarray(levels, dtype=float)
    if levels.size != N_PANELS:
        raise ValueError(f"expected {N_PANELS} panel levels")
    return ShadedPvArray(cell_irradiance(levels), n_groups=n_groups, **kw)


if __name__ == "__main__":
    print(f"{'case':<28}{'peaks':>7}{'global':>12}{'at':>9}")
    print("-" * 56)
    for name, arr in [
        ("uniform", ShadedPvArray()),
        ("outer panel at 60 %", panel_shade([1.0, 1.0, 0.6])),
        ("outer panel at 20 %", panel_shade([1.0, 1.0, 0.2])),
        ("centre panel at 20 %", panel_shade([1.0, 0.2, 1.0])),
        ("roll 40 deg, sun at 30", rolled(40.0)),
    ]:
        p, v = arr.maximum_power()
        print(f"{name:<28}{len(arr.local_maxima()):>7}"
              f"{p:>10.1f} W{v:>8.1f} V")
