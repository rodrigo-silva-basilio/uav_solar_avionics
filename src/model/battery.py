from bisect import bisect_right
from config import params


def _ocv_cell(soc: float) -> float:
    """Per-cell open-circuit voltage, linear interpolation on datasheet points."""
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
    """Charge-counting battery model (Coulomb counting).

    dSoC/dt = I_bat / Q, with I_bat = net_power_w / V_bat and V_bat = OCV(soc).
    Sign convention: net_power_w > 0 charges the pack (SoC rises), matching the
    energy-model contract. Internal resistance is ignored (OCV, not terminal
    voltage under load); this is a stated limitation at this stage.

    clamp_floor defaults True and reproduces the validated behaviour for every
    existing caller. clamp_floor=False keeps the upper clamp but lets SoC fall
    below MIN_SOC, for a diagnostic shadow trajectory only; it must never feed
    back into the real integration.
    """
    q_ah = params.BATTERY_CAPACITY_AH
    v_bat = ocv_from_soc(soc)            # pack voltage, > 0 across the band
    i_bat = net_power_w / v_bat          # A; > 0 while charging
    soc_next = soc + (i_bat * step_h) / q_ah

    floor_hit = soc_next <= params.MIN_SOC
    if clamp_floor:
        soc_next = max(params.MIN_SOC, min(params.MAX_SOC, soc_next))
    else:
        soc_next = min(params.MAX_SOC, soc_next)
    return soc_next, floor_hit
