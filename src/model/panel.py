"""PV array power: v0 clear-sky proxy and v1 irradiance model."""
import math

from config import params


def clear_sky_power(hour: float) -> float:
    """v0 proxy: half-sine output between sunrise and sunset."""
    if hour < params.SUNRISE_H or hour > params.SUNSET_H:
        return 0.0
    phase = math.pi * (hour - params.SUNRISE_H) / (params.SUNSET_H - params.SUNRISE_H)
    return params.PV_PEAK_POWER_W * math.sin(phase) * params.MPPT_EFFICIENCY


def cell_temperature(irradiance: float, t_amb_c: float) -> float:
    """NOCT model: T_cell = T_amb + (NOCT - 20) / 800 * G."""
    return t_amb_c + (params.NOCT_C - 20.0) / 800.0 * irradiance


def k_temp(irradiance: float, t_amb_c: float) -> float:
    """Relative power derating against a 25 degC cell (C60: -0.32 %/degC)."""
    return 1.0 + params.CELL_TC_P_PER_C * (cell_temperature(irradiance, t_amb_c) - 25.0)


def power_from_irradiance(irradiance: float, t_amb_c: float) -> float:
    """Converter output power (W) from in-plane irradiance (W/m2), v1.

    P = G * A_cells * eta_STC * k_temp * eta_mismatch * eta_camber
        * eta_conversion * eta_tracking

    The area is the cell area, not the wing area.
    """
    if irradiance <= 0.0:
        return 0.0
    return (
        irradiance
        * params.ARRAY_CELL_AREA_M2
        * params.CELL_EFF_STC
        * k_temp(irradiance, t_amb_c)
        * params.ETA_MISMATCH_WIRING
        * params.ETA_CAMBER
        * params.ETA_CONVERSION
        * params.ETA_TRACKING
    )
