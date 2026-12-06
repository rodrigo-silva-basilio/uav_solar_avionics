"""Tests of how the energy model counts unmet load.

A step that reaches the battery floor must charge to unmet energy only the
part of its deficit the pack could not deliver. Charging the whole step makes
unmet energy jump by up to one step of load (11.25 Wh at 45 W and 15 min)
when a floor entry crosses a step boundary.
"""
from __future__ import annotations

from contextlib import contextmanager

from config import params
from src.model.battery import ocv_from_soc
from src.model.simulation import (_run_day, pvgis_daily_profiles,
                                  simulate_persistence)
from src.utils.pvgis import fetch_ghi_series, fetch_temp_series


@contextmanager
def _overridden(**overrides):
    previous = {k: getattr(params, k) for k in overrides}
    try:
        for key, value in overrides.items():
            setattr(params, key, value)
        yield
    finally:
        for key, value in previous.items():
            setattr(params, key, value)


def test_floor_entry_charges_only_the_shortfall():
    """A day with no generation, starting just above the floor.

    The pack delivers the energy stored between the starting SoC and the
    floor. Only the rest of the load is unmet.
    """
    soc0 = params.MIN_SOC + 0.01
    day = _run_day(lambda t: 0.0, soc0)
    load_wh = params.LOAD_POWER_W * params.DAY_HOURS
    # Stored energy linearised at the starting OCV, as in battery_step.
    stored_wh = 0.01 * params.BATTERY_CAPACITY_AH * ocv_from_soc(soc0)
    assert abs(day["unmet_wh"] - (load_wh - stored_wh)) < 1e-6
    expected_hours = params.DAY_HOURS * (1.0 - stored_wh / load_wh)
    assert abs(day["hours_at_floor"] - expected_hours) < 1e-6


def test_unmet_is_smooth_in_an_efficiency_factor():
    """Equal steps in ETA_CONVERSION give nearly equal steps in unmet energy.

    Whole-step counting gives second differences of about 11 Wh on this grid.
    Counting only the shortfall keeps them under 1 Wh.
    """
    profiles = pvgis_daily_profiles(
        fetch_ghi_series(), fetch_temp_series(),
        params.SIM_START_DAY, params.SIM_N_DAYS)
    values = []
    for eta in (0.950, 0.955, 0.960, 0.965, 0.970, 0.975, 0.980):
        with _overridden(ETA_CONVERSION=eta):
            values.append(simulate_persistence(profiles)["unmet_wh"])
    second = [values[i - 1] - 2 * values[i] + values[i + 1]
              for i in range(1, len(values) - 1)]
    assert max(abs(x) for x in second) < 1.0, second
