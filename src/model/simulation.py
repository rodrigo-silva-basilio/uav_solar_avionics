from collections.abc import Callable, Sequence

from config import params
from src.model.battery import battery_step
from src.model.panel import clear_sky_power, power_from_irradiance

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


def simulate_day(generation_fn: GenerationFn | None = None) -> dict:
    if generation_fn is None:
        generation_fn = clear_sky_power

    day = _run_day(generation_fn, params.INITIAL_SOC)
    summary = {
        "generated_wh": day["generated_wh"],
        "consumed_wh": day["consumed_wh"],
        "balance_wh": day["generated_wh"] - day["consumed_wh"],
        "initial_soc": params.INITIAL_SOC,
        "final_soc": day["final_soc"],
        "min_soc": day["min_soc"],
        "floor_hit": day["floor_hit"],
        "persistent": (
            not day["floor_hit"]
            and day["generated_wh"] - day["consumed_wh"] >= 0
            and day["final_soc"] >= params.INITIAL_SOC - 1e-9
        ),
    }
    return {
        "times": day["times"],
        "pv_power": day["pv_power"],
        "load_power": day["load_power"],
        "soc": day["soc"],
        "summary": summary,
    }


def simulate_persistence(
    profiles: Sequence[GenerationFn], initial_soc: float | None = None
) -> dict:
    if initial_soc is None:
        initial_soc = params.MAX_SOC

    soc = initial_soc
    per_day: list[dict] = []
    floor_hit = False

    for generation_fn in profiles:
        day = _run_day(generation_fn, soc)
        soc = day["final_soc"]
        floor_hit = floor_hit or day["floor_hit"]
        per_day.append(
            {
                "generated_wh": day["generated_wh"],
                "min_soc": day["min_soc"],
                "final_soc": day["final_soc"],
                "floor_hit": day["floor_hit"],
            }
        )

    first_day_end = per_day[0]["final_soc"] if per_day else initial_soc
    min_margin = (
        min(d["min_soc"] for d in per_day) - params.MIN_SOC if per_day else 0.0
    )

    return {
        "initial_soc": initial_soc,
        "final_soc": soc,
        "floor_hit": floor_hit,
        "min_margin": min_margin,
        "per_day": per_day,
        "persistent": not floor_hit and soc >= first_day_end - 1e-2,
    }


def pvgis_daily_profiles(
    ghi_series: Sequence[float], start_day: int, n_days: int
) -> list[GenerationFn]:
    """Slice an hourly GHI series into per-day generation functions (v1).

    Each returned function maps hour-of-day [0, 24) to array power (W), holding
    the hourly PVGIS value across the sub-hourly integration step. start_day is
    the zero-based day-of-year index into the series.
    """
    profiles: list[GenerationFn] = []
    for day in range(n_days):
        base = (start_day + day) * 24
        day_ghi = ghi_series[base : base + 24]

        # Bind day_ghi per iteration; a bare closure would capture the loop
        # variable and make every profile read the last day.
        def make_profile(hourly: Sequence[float]) -> GenerationFn:
            def generation_fn(t: float) -> float:
                return power_from_irradiance(hourly[int(t) % 24])
            return generation_fn

        profiles.append(make_profile(day_ghi))
    return profiles
