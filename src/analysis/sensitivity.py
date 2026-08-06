"""Sensitivity of the persistence verdict to model premises.

Question it answers
    Does the converter's behaviour move the verdict by as much as, or more
    than, the uncertainty in the other premises? Only then does the strong
    form of the thesis hold, that the converter decides viability. If it does
    not, the honest fallback is that the ideal-converter assumption is
    adequate within some stated margin.

Two classes of axis, deliberately kept apart
    Uncertainty axes are quantities nobody chose and nobody has measured:
    mismatch and wiring allowance, cell NOCT, tracking and conversion
    efficiency, battery capacity. They carry error bars.

    Decision axes are choices: the flight load floor and the mission window.
    They are reported separately because a choice and an unmeasured premise
    are not comparable quantities, and ranking them in one table would imply
    they are.

Metric
    Cumulative unmet energy over the window [Wh], that is the load energy the
    battery could not supply while pinned at its floor. Sustainable harvest
    power [W] is reported alongside because it is what compares directly
    against the calm-air load floor.
"""

from __future__ import annotations

from contextlib import contextmanager

from config import params
from src.model.simulation import pvgis_daily_profiles, simulate_persistence
from src.utils.pvgis import fetch_ghi_series, fetch_temp_series


@contextmanager
def _overridden(**overrides):
    """Temporarily replace module-level parameters, then restore them.

    The generation closures read params at call time, so the irradiance
    profiles can be built once and reused across every case.
    """
    previous = {k: getattr(params, k) for k in overrides}
    try:
        for key, value in overrides.items():
            setattr(params, key, value)
        yield
    finally:
        for key, value in previous.items():
            setattr(params, key, value)


def run_case(profiles, **overrides) -> dict:
    """Run the v1 persistence simulation under a set of premise overrides."""
    with _overridden(**overrides):
        result = simulate_persistence(profiles)
        harvest = sum(d["generated_wh"] for d in result["per_day"])
        hours = params.DAY_HOURS * len(profiles)
        return {
            "unmet_wh": result["unmet_wh"],
            "harvest_wh": harvest,
            "sustainable_w": harvest / hours,
            "hours_at_floor": result["hours_at_floor"],
            "persistent": result["persistent"],
        }


# Quantities with genuine uncertainty: (parameter, low, high, justification)
UNCERTAINTY_AXES = {
    "mismatch/wiring": (
        "ETA_MISMATCH_WIRING", 0.94, 0.99,
        "engineering allowance, never measured against a wing layout",
    ),
    "camber": (
        "ETA_CAMBER", 0.90, 0.96,
        "section camber and diffuse fraction, both estimated: the band is "
        "wider than the mismatch one because it rests on two geometric "
        "unknowns rather than a single allowance",
    ),
    "cell NOCT": (
        "NOCT_C", 40.0, 55.0,
        "wing lamination raises it, cruise-speed convection lowers it",
    ),
    "tracking eff": (
        "ETA_TRACKING", 0.96, 0.99,
        "literature ladder for uniform irradiance; partial shading is a "
        "separate risk that would widen this band substantially",
    ),
    "conversion eff": (
        "ETA_CONVERSION", 0.95, 0.98,
        "synchronous buck, to be measured on the bench",
    ),
    "battery cap": (
        "BATTERY_CAPACITY_AH", 34.6, 42.2,
        "rated vs typical cell capacity, plus pack derating",
    ),
}

# Choices, not uncertainties. Reported separately.
DECISION_AXES = {
    "flight load": (
        "LOAD_POWER_W", 40.0, 50.0,
        "calm-air floor vs typical cruise with wind penalty",
    ),
}


def sweep(profiles, axes: dict) -> list[tuple]:
    """One-at-a-time sweep. Returns rows sorted by descending swing."""
    rows = []
    for label, (key, low, high, note) in axes.items():
        lo = run_case(profiles, **{key: low})
        hi = run_case(profiles, **{key: high})
        rows.append((label, lo, hi, abs(hi["unmet_wh"] - lo["unmet_wh"]), note))
    rows.sort(key=lambda r: -r[3])
    return rows


def _print_rows(title: str, rows: list[tuple]) -> None:
    print(f"\n{title}")
    print(f"{'axis':<18}{'unmet lo':>11}{'unmet hi':>11}"
          f"{'swing Wh':>11}{'W lo':>8}{'W hi':>8}")
    print("-" * 67)
    for label, lo, hi, swing, _ in rows:
        print(f"{label:<18}{lo['unmet_wh']:>11.0f}{hi['unmet_wh']:>11.0f}"
              f"{swing:>11.0f}{lo['sustainable_w']:>8.1f}"
              f"{hi['sustainable_w']:>8.1f}")


def main() -> None:
    profiles = pvgis_daily_profiles(
        fetch_ghi_series(), fetch_temp_series(),
        params.SIM_START_DAY, params.SIM_N_DAYS,
    )

    base = run_case(profiles)
    load_wh = params.LOAD_POWER_W * params.DAY_HOURS * params.SIM_N_DAYS

    print("=" * 67)
    print(f"Persistence verdict sensitivity, {params.SIM_N_DAYS}-day window "
          f"from day {params.SIM_START_DAY}")
    print("=" * 67)
    print(f"nominal harvest      {base['harvest_wh']:8.1f} Wh")
    print(f"nominal consumption  {load_wh:8.1f} Wh")
    print(f"nominal unmet        {base['unmet_wh']:8.1f} Wh")
    print(f"sustainable power    {base['sustainable_w']:8.2f} W  "
          f"(load floor {params.LOAD_POWER_W:.0f} W)")

    unc = sweep(profiles, UNCERTAINTY_AXES)
    dec = sweep(profiles, DECISION_AXES)
    _print_rows("UNCERTAINTY AXES (error bars)", unc)
    _print_rows("DECISION AXES (consequences of a choice, not error bars)", dec)

    print("\njustification per axis:")
    for label, _, _, _, note in unc + dec:
        print(f"  {label:<18} {note}")

    print("\nNormalised by band width, since the bands are chosen, not measured:")
    print(f"{'axis':<18}{'band pp':>9}{'Wh per pp':>12}")
    for label, _, _, swing, _ in unc:
        key, low, high, _ = UNCERTAINTY_AXES[label]
        span = abs(high - low)
        pp = span * 100 if span < 1 else span
        print(f"{label:<18}{pp:>9.1f}{swing / pp:>12.1f}")

    print("\nThe ranking above is only as meaningful as the bands feeding it,\n"
          "and every band here is an engineering judgement. What the sweep does\n"
          "establish is the gap between the two classes: the largest single\n"
          "uncertainty is a fraction of the load decision.")


if __name__ == "__main__":
    main()
