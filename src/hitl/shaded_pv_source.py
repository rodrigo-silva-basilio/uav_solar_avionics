"""Array under non-uniform illumination, for HITL case (c).

Under partial shading the bypass diodes put steps in the I-V curve and
several maxima in the P-V curve. pdu_shading studies that curve with an
idealised P&O. This class presents the same cell model and bypass topology
to the HITL plant, so that the compiled firmware can be run against it. It
has the same interface as pv_source.PvArray.

As in pdu_shading, reverse breakdown of a shaded cell is not modelled: the
bypass diodes are assumed to keep every cell out of that region.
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

    `profile` is the shape, normalised to a peak of one, and `irradiance`
    scales it. The shading pattern and the light level stay independent.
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

        An upper bound for the string current.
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
        """Lookups for current(), computed once per curve.

        Since current() is called forty times per frame (four RK4 stages,
        ten substeps), the sort is not repeated there.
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

        Interpolated on the sampled curve, which with bypass diodes is
        piecewise and has no closed-form inverse. Clamped at -10*Isc past
        open circuit, as in pv_source.
        """
        v, i = self._curve()
        floor = -10.0 * self.photocurrent
        v_oc = self._v_oc
        if v_terminal >= v_oc:
            # Past open circuit, continue with the diode exponential as
            # pv_source does. At Voc each cell's diode carries its own
            # photocurrent, and the exponential in the excess voltage is
            # scaled by that instead of I_SAT. The brightest cell gives the
            # stiffest (conservative) slope. The curve is sampled in
            # increasing current, with open circuit at index 0.
            k_oc = self._k_oc
            excess = (v_terminal - v_oc) / self.n_cells
            arg = excess / (N_IDEALITY * VT)
            if arg > 30.0:
                return floor
            out = float(i[k_oc]) - self.photocurrent * (np.exp(arg) - 1.0)
            return out if out > floor else floor
        if v_terminal <= self._v_min:
            # Below the sampled range the string is effectively shorted: hold
            # the current at minimum voltage. The converter never goes here.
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

        This is the denominator of the tracking efficiency in case (c).
        """
        v, i = self._curve()
        p = v * i
        k = int(np.argmax(p))
        return float(p[k]), float(v[k])

    # -- for reporting -----------------------------------------------------
    def local_maxima(self, min_prominence_w: float = 1.0) -> list[tuple]:
        """Peaks in the P-V curve, as (voltage, power), in order of voltage.

        Lets case (c) report which peak the firmware settled on.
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
