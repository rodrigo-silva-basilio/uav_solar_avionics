"""Battery pack: OCV(SoC) table and Coulomb-counting step."""
from bisect import bisect_right

from config import params


def _ocv_cell(soc: float) -> float:
    """Per-cell open-circuit voltage, linear interpolation on the OCV table."""
    xs = params.OCV_SOC_POINTS
    ys = params.OCV_CELL_V
    if soc <= xs[0]:
        return ys[0]
    if soc >= xs[-1]:
        return ys[-1]
    i = bisect_right(xs, soc)
    x0, x1 = xs[i - 1], xs[i]
    y0, y1 = ys[i - 1], ys[i]
    return y0 + (y1 - y0) * (soc - x0) / (x1 - x0)


def ocv_from_soc(soc: float) -> float:
    """Pack open-circuit voltage (6S) at a given SoC."""
    return params.BATTERY_SERIES * _ocv_cell(soc)


def battery_step(
    soc: float, net_power_w: float, step_h: float, *, clamp_floor: bool = True
) -> tuple[float, bool]:
    """One Coulomb-counting step. Returns (new SoC, floor reached).

    dSoC/dt = I_bat / Q with I_bat = P_net / OCV(SoC), evaluated at the start
    of the step. P_net > 0 charges the pack. Internal resistance is ignored.

    clamp_floor=False keeps the upper clamp but lets SoC fall below MIN_SOC.
    It is for diagnostic shadow trajectories only and must not feed back into
    the main integration.
    """
    q_ah = params.BATTERY_CAPACITY_AH
    v_bat = ocv_from_soc(soc)
    i_bat = net_power_w / v_bat  # A, positive while charging
    soc_next = soc + (i_bat * step_h) / q_ah

    floor_hit = soc_next <= params.MIN_SOC
    if clamp_floor:
        soc_next = max(params.MIN_SOC, min(params.MAX_SOC, soc_next))
    else:
        soc_next = min(params.MAX_SOC, soc_next)
    return soc_next, floor_hit
