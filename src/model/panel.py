import math
from config import params

def clear_sky_power(hour: float) -> float:
    if hour < params.SUNRISE_H or hour > params.SUNSET_H:
        return 0.0
        
    phase = math.pi * (hour - params.SUNRISE_H) / (params.SUNSET_H - params.SUNRISE_H)
    return params.PV_PEAK_POWER_W * math.sin(phase) * params.MPPT_EFFICIENCY

def power_from_irradiance(irradiance: float) -> float:
    """Array output from plane-of-array irradiance (v1).

    P = G * area * eta_cell * eta_packing * eta_mppt

    Mirrors the loss chain embedded in clear_sky_power's array peak, so
    both generation models agree at a given irradiance.
    """
    if irradiance <= 0.0:
        return 0.0
    return (
        irradiance
        * params.PANEL_AREA_M2
        * params.CELL_EFFICIENCY
        * params.PACKING_EFFICIENCY
        * params.MPPT_EFFICIENCY
    )