import math
from config import params

def clear_sky_power(hour: float) -> float:
    if hour < params.SUNRISE_H or hour > params.SUNSET_H:
        return 0.0
        
    phase = math.pi * (hour - params.SUNRISE_H) / (params.SUNSET_H - params.SUNRISE_H)
    return params.PV_PEAK_POWER_W * math.sin(phase) * params.MPPT_EFFICIENCY