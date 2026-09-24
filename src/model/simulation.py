from collections.abc import Callable, Sequence

from config import params
from src.model.battery import battery_step
from src.model.panel import clear_sky_power, power_from_irradiance

GenerationFn = Callable[[float], float]

# --- module constants -------------------------------------------------

# Boundary between a window that holds and one that erodes reserve. This is
# part of the definition of the verdict, not a property of the aircraft, which
# is why it lives here and not in params: sweeping it would only show that
# moving the definition of success changes how many successes there are.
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
    floor_steps = 0          # steps where the floor clamp engaged (duration)
    unmet_wh = 0.0           # load energy unsupplied while pinned at the floor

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
            if hit:
                # While clamped the battery cannot deliver the deficit power;
                # that unmet load is the physical energy shortfall of the run.
                floor_steps += 1
                unmet_wh += max(0.0, p_load - p_pv) * step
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
        "hours_at_floor": floor_steps * step,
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

    # Continuous timeline across all days, for the multi-day SoC plot.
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
        # Offset each day's hour-of-day into a running day-fraction axis; drop
        # the duplicated midnight sample (t=24) except on the final day.
        last = day_idx == len(profiles) - 1
        pts = zip(day["times"], day["soc"], day["pv_power"])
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
    closing = [d["final_soc"] for d in per_day]
    half = len(closing) // 2
    # A trend needs two halves. With one day, --n-days 1 on the command
    # line, the first half is empty and the division used to raise.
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
        # Two distinct failure modes, and only one of them is a
        # property of the window-year pair. unmet_wh > 0 is physical:
        # load the battery could not supply. drain is a trend statistic
        # over the daily closing SoC, and a +/-3 day slide of the window
        # start flips it while leaving unmet untouched (measured, 56
        # windows, 31 August). It is also undefined once the floor
        # clamp engages: the clamp destroys the trajectory the
        # statistic describes, and 2016 day 183 shows drain at -0.12
        # with 5.8 hours of unserved load. Gate it on unmet == 0 so it
        # is only ever read where it means something.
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
    """Slice hourly GHI and T2m series into per-day generation functions (v1).

    Each returned function maps hour-of-day [0, 24) to array power (W), holding
    the hourly PVGIS value across the sub-hourly integration step. start_day is
    the zero-based day-of-year index into the series. ghi_series and
    temp_series must be aligned index-for-index (both come from the same
    PVGIS payload via src.utils.pvgis).
    """
    needed = (start_day + n_days) * 24
    if start_day < 0 or needed > min(len(ghi_series), len(temp_series)):
        # Past the end the slices come back short, and the failure surfaced
        # as an IndexError from inside the integrator, hours into the day.
        raise ValueError(
            f"days {start_day} to {start_day + n_days - 1} need {needed} "
            f"hourly samples; the series has {len(ghi_series)}")
    profiles: list[GenerationFn] = []
    for day in range(n_days):
        base = (start_day + day) * 24
        day_ghi = ghi_series[base : base + 24]
        day_temp = temp_series[base : base + 24]

        # Bind day_ghi/day_temp per iteration; a bare closure would capture
        # the loop variable and make every profile read the last day.
        def make_profile(hourly: Sequence[float], hourly_temp: Sequence[float]) -> GenerationFn:
            def generation_fn(t: float) -> float:
                idx = int(t) % 24
                return power_from_irradiance(hourly[idx], hourly_temp[idx])
            return generation_fn

        profiles.append(make_profile(day_ghi, day_temp))
    return profiles
