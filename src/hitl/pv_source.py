"""The array as a non-linear source, for the hardware-in-the-loop plant.

The converter model needs current as a function of terminal voltage, not a
fixed supply. That difference is the whole point: a fixed supply has no
maximum power point, so a tracker run against one measures nothing.

The cell model is the one already fitted to the SunPower C60 datasheet in
pdu_shading, imported rather than restated. Series resistance is absent
there, which the fitted ideality factor of 1.51 absorbs: it is high for a
back-contact cell and that is the tell. Fill factor and both datasheet points
come out right, so the peak sits where it should, but the curve between the
short-circuit and maximum power regions is softer than reality. It matters
for how a tracker crosses that region and not for where it lands.
"""
from __future__ import annotations

import math

from src.analysis.pdu_shading import (CELL_ISC, I_SAT, N_CELLS, N_IDEALITY, VT,
                        cell_voltage)

# Temperature coefficients, per cell, from the C60 datasheet.
DV_DT_V_PER_C = -1.8e-3
STC_TEMP_C = 25.0
STC_IRRADIANCE = 1000.0


class PvArray:
    """N cells in series under uniform irradiance.

    Irradiance and temperature are attributes rather than call arguments so a
    scenario can move them between control cycles, which is what the cloud
    edge and low irradiance cases need.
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

        Applied on both the current and voltage paths through one property,
        because an earlier version corrected only one of them: the curve then
        did not close on itself, and the reference peak the tracker is scored
        against disagreed with the plant it was tracking.
        """
        return DV_DT_V_PER_C * (self.temperature_c - STC_TEMP_C)

    @property
    def photocurrent(self) -> float:
        """Short-circuit current at present conditions [A].

        Linear in irradiance. The temperature coefficient of Isc is a few
        hundredths of a per cent per degree and is left out.
        """
        return CELL_ISC * self.irradiance / STC_IRRADIANCE

    def current(self, v_terminal: float) -> float:
        """Array current [A] at a terminal voltage [V].

        Inverts the single-diode equation for current rather than voltage,
        since the plant integrates with voltage as the state.
        """
        iph = self.photocurrent
        if iph <= 0.0:
            return 0.0

        v_cell = v_terminal / self.n_cells - self._v_shift

        # Past open circuit the diode conducts hard and the current runs away
        # exponentially. The plant transiently visits voltages the array
        # cannot hold, so this is bounded: an earlier version clamped where
        # the exponential overflows in double precision, which is far past
        # where the answer stops meaning anything and left the function
        # non-monotonic, jumping from -5e19 at 200 V to -1e3 at 300 V.
        #
        # Ten times the short-circuit current is well beyond anything the
        # converter can reach and keeps the curve monotonic, which is what an
        # integrator crossing the region needs. It is a numerical guard, not
        # a model of forward conduction, which this does not describe.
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

        Swept rather than solved. This is the reference the tracker is scored
        against, so a closed form that quietly disagreed with the curve the
        plant actually presents would defeat the purpose.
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
