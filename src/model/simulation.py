"""Energy balance of the aircraft: one day (v0) and several days (v1)."""
from collections.abc import Callable, Sequence

from config import params
from src.model.battery import battery_step, ocv_from_soc
from src.model.panel import clear_sky_power, power_from_irradiance

GenerationFn = Callable[[float], float]

# Largest acceptable fall in mean closing SoC between the two halves of a
# window. It belongs to the definition of persistence, not to the aircraft,
# and is therefore kept here and not in params.
DRAIN_LIMIT = 0.015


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
    floor_time_h = 0.0  # time pinned at the floor, fractional steps
    unmet_wh = 0.0      # load energy not supplied while at the floor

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
            soc_prev = soc
            soc, hit = battery_step(soc, p_pv - p_load, step)
            floor_hit = floor_hit or hit
            if hit:
                # Only the part of the deficit the pack could not deliver
                # before reaching the floor is unmet. Stored energy uses the
                # same linearisation as battery_step (OCV at step start).
                deficit_wh = max(0.0, p_load - p_pv) * step
                stored_wh = max(0.0, soc_prev - params.MIN_SOC) * (
                    params.BATTERY_CAPACITY_AH * ocv_from_soc(soc_prev))
                step_unmet = max(0.0, deficit_wh - stored_wh)
                unmet_wh += step_unmet
                if deficit_wh > 0.0:
                    floor_time_h += step * step_unmet / deficit_wh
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
        "hours_at_floor": floor_time_h,
        "unmet_wh": unmet_wh,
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
        "hours_at_floor": day["hours_at_floor"],
        "unmet_wh": day["unmet_wh"],
        "floor_hit": day["floor_hit"],
        "day_persistent": (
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

    # Continuous timeline across all days, for the multi-day plot.
    days_axis: list[float] = []
    soc_timeline: list[float] = []
    pv_timeline: list[float] = []

    for day_idx, generation_fn in enumerate(profiles):
        day = _run_day(generation_fn, soc)
        soc = day["final_soc"]
        floor_hit = floor_hit or day["floor_hit"]
        per_day.append(
            {
                "generated_wh": day["generated_wh"],
                "min_soc": day["min_soc"],
                "final_soc": day["final_soc"],
                "floor_hit": day["floor_hit"],
                "hours_at_floor": day["hours_at_floor"],
                "unmet_wh": day["unmet_wh"],
            }
        )
        # Drop the t = 24 h sample except on the last day. It duplicates the
        # next day's midnight.
        last = day_idx == len(profiles) - 1
        pts = zip(day["times"], day["soc"], day["pv_power"], strict=True)
        for t, soc_t, pv_t in pts:
            if t >= params.DAY_HOURS and not last:
                continue
            days_axis.append(day_idx + t / params.DAY_HOURS)
            soc_timeline.append(soc_t)
            pv_timeline.append(pv_t)

    min_margin = (
        min(d["min_soc"] for d in per_day) - params.MIN_SOC if per_day else 0.0
    )
    hours_at_floor = sum(d["hours_at_floor"] for d in per_day)
    unmet_wh = sum(d["unmet_wh"] for d in per_day)
    # Drain: mean closing SoC of the first half minus that of the second.
    # Undefined for a one-day window.
    closing = [d["final_soc"] for d in per_day]
    half = len(closing) // 2
    drain = (sum(closing[:half]) / half
             - sum(closing[half:]) / (len(closing) - half)) if half else 0.0

    return {
        "initial_soc": initial_soc,
        "final_soc": soc,
        "floor_hit": floor_hit,
        "min_margin": min_margin,
        "hours_at_floor": hours_at_floor,
        "unmet_wh": unmet_wh,
        "per_day": per_day,
        "days_axis": days_axis,
        "soc_timeline": soc_timeline,
        "pv_timeline": pv_timeline,
        "drain": drain,
        # Two failure modes. Unmet energy is load the battery could not
        # supply. Drain is a trend in closing SoC. It is sensitive to where
        # the window starts and meaningless once the floor clamp has acted,
        # hence it is only used when unmet energy is zero.
        "unmet_wh_positive": unmet_wh > 0.0,
        "drain_exceeded": unmet_wh <= 0.0 and drain > DRAIN_LIMIT,
        "persistent": unmet_wh <= 0.0 and drain <= DRAIN_LIMIT,
    }


def pvgis_daily_profiles(
    ghi_series: Sequence[float],
    temp_series: Sequence[float],
    start_day: int,
    n_days: int,
) -> list[GenerationFn]:
    """Slice hourly GHI and air temperature into per-day generation functions.

    Each function maps hour of day [0, 24) to array power (W), holding the
    hourly PVGIS value over the hour. Since PVGIS hours are UTC, days run
    from UTC midnight. start_day is a zero-based day index into the series. Both
    series must come from the same PVGIS payload so that they line up.
    """
    available = min(len(ghi_series), len(temp_series))
    needed = (start_day + n_days) * 24
    if start_day < 0 or needed > available:
        raise ValueError(
            f"days {start_day} to {start_day + n_days - 1} need {needed} "
            f"hourly samples; the series has {available}")
    profiles: list[GenerationFn] = []
    for day in range(n_days):
        base = (start_day + day) * 24
        day_ghi = ghi_series[base : base + 24]
        day_temp = temp_series[base : base + 24]

        # A factory binds this day's slices. A bare closure would see the
        # last day's values.
        def make_profile(hourly: Sequence[float], hourly_temp: Sequence[float]) -> GenerationFn:
            def generation_fn(t: float) -> float:
                idx = int(t) % 24
                return power_from_irradiance(hourly[idx], hourly_temp[idx])
            return generation_fn

        profiles.append(make_profile(day_ghi, day_temp))
    return profiles
