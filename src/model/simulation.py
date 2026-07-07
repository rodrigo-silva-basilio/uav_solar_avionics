from collections.abc import Callable, Sequence

from config import params
from src.model.battery import battery_step
from src.model.panel import clear_sky_power

GenerationFn = Callable[[float], float]

def _run_day(generation_fn: GenerationFn, initial_soc: float) -> dict:
    step = params.STEP_H
    n_steps = int(round(params.DAY_HOURS / step))

    times: list[float] = []
    pv_power: list[float] = []
    load_power: list[float] = []
    soc_series: list[float] = []

    soc = initial_soc
    generated_wh = consumed_wh = 0.0
    min_soc = soc
    floor_hit = False

    for i in range(n_steps + 1):
        t = i * step
        p_pv = generation_fn(t)
        p_load = params.LOAD_POWER_W

        times.append(t)
        pv_power.append(p_pv)
        load_power.append(p_load)
        soc_series.append(soc)

        if i < n_steps:
            generated_wh += p_pv * step
            consumed_wh += p_load * step
            soc, hit = battery_step(soc, p_pv - p_load, step)
            floor_hit = floor_hit or hit
            min_soc = min(min_soc, soc)

    return {
        "times": times,
        "pv_power": pv_power,
        "load_power": load_power,
        "soc": soc_series,
        "generated_wh": generated_wh,
        "consumed_wh": consumed_wh,
        "final_soc": soc,
        "min_soc": min_soc,
        "floor_hit": floor_hit,
    }