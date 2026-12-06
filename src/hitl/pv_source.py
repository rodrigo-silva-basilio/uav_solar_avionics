"""Uniform array as a non-linear current source for the HITL plant.

Uses the single-diode cell model fitted to the SunPower C60 datasheet in
pdu_shading. That fit has no series resistance. The ideality factor of 1.51
absorbs it. Voc, Isc and the maximum power point match the datasheet, but
the knee between Isc and the MPP is softer than the real cell. This affects
how a tracker crosses that region but not where it settles.
"""
from __future__ import annotations

import math

from src.analysis.pdu_shading import (CELL_ISC, I_SAT, N_CELLS, N_IDEALITY, VT,
                                      cell_voltage)

# Voltage temperature coefficient per cell, from the C60 datasheet.
DV_DT_V_PER_C = -1.8e-3
STC_TEMP_C = 25.0
STC_IRRADIANCE = 1000.0


class PvArray:
    """N cells in series under uniform irradiance.

    Irradiance and temperature are attributes so that a scenario can change
    them between control periods.
    """

    def __init__(self, n_cells: int = N_CELLS,
                 irradiance: float = STC_IRRADIANCE,
                 temperature_c: float = STC_TEMP_C) -> None:
        self.n_cells = n_cells
        self.irradiance = irradiance
        self.temperature_c = temperature_c

    @property
    def _v_shift(self) -> float:
        """Per-cell voltage offset from temperature [V].

        Used by both current() and voltage() so that the two stay inverses.
        """
        return DV_DT_V_PER_C * (self.temperature_c - STC_TEMP_C)

    @property
    def photocurrent(self) -> float:
        """Short-circuit current at present conditions [A].

        Linear in irradiance. The Isc temperature coefficient (a few
        hundredths of a per cent per degree) is neglected.
        """
        return CELL_ISC * self.irradiance / STC_IRRADIANCE

    def current(self, v_terminal: float) -> float:
        """Array current [A] at a terminal voltage [V].

        Solved for current because the plant has voltage as the state.
        """
        iph = self.photocurrent
        if iph <= 0.0:
            return 0.0

        v_cell = v_terminal / self.n_cells - self._v_shift

        # Past open circuit the diode current grows exponentially and the
        # plant can transiently overshoot there. The clamp at -10*Isc is far
        # beyond anything the converter reaches and keeps the curve monotonic
        # for the integrator. It is a numerical guard and does not model
        # forward conduction.
        floor = -10.0 * iph
        arg = v_cell / (N_IDEALITY * VT)
        if arg > 30.0:
            return floor
        i = iph - I_SAT * (math.exp(arg) - 1.0)
        return i if i > floor else floor

    def voltage(self, i_terminal: float) -> float:
        """Array voltage [V] at a given current, for reference curves."""
        iph = self.photocurrent
        if i_terminal >= iph:
            return 0.0
        return self.n_cells * (cell_voltage(i_terminal, iph) + self._v_shift)

    def maximum_power(self, n_points: int = 20000) -> tuple[float, float]:
        """Peak power [W] and the voltage it occurs at [V].

        Swept on the same curve the plant presents, since this is the
        reference the tracking efficiency is computed against.
        """
        iph = self.photocurrent
        if iph <= 0.0:
            return 0.0, 0.0

        best_p = best_v = 0.0
        for k in range(1, n_points):
            i = iph * k / n_points
            v = self.voltage(i)
            p = v * i
            if p > best_p:
                best_p, best_v = p, v
        return best_p, best_v


if __name__ == "__main__":
    print(f"{'G [W/m2]':>10}{'T [C]':>8}{'Voc [V]':>10}"
          f"{'Isc [A]':>10}{'Pmp [W]':>10}{'Vmp [V]':>10}")
    print("-" * 58)
    for g, t in [(1000, 25), (1000, 45), (800, 40), (500, 35),
                 (200, 30), (100, 25)]:
        array = PvArray(irradiance=g, temperature_c=t)
        p_mp, v_mp = array.maximum_power()
        print(f"{g:>10}{t:>8}{array.voltage(0.0):>10.2f}"
              f"{array.photocurrent:>10.2f}{p_mp:>10.1f}{v_mp:>10.2f}")
