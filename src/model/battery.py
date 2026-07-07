from config import params

def battery_step(soc: float, net_power_w: float, step_h: float) -> tuple[float, bool]:
    capacity = params.BATTERY_CAPACITY_WH
    energy_wh = soc * capacity + net_power_w * step_h
    
    floor_hit = energy_wh <= params.MIN_SOC * capacity
    
    energy_wh = max(
        params.MIN_SOC * capacity, min(params.MAX_SOC * capacity, energy_wh)
    )
    
    return energy_wh / capacity, floor_hit