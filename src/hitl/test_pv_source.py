"""Checks on the array model used by the HITL plant.

    PYTHONPATH=src/analysis python -m src.hitl.test_pv_source
"""
from __future__ import annotations

from src.hitl.pv_source import PvArray

failures = 0


def check(condition: bool, what: str) -> None:
    global failures
    print(f"  {what:<56} {'ok' if condition else 'FAIL'}")
    failures += not condition


def test_reproduces_the_datasheet() -> None:
    print("datasheet at STC")
    a = PvArray()
    p_mp, v_mp = a.maximum_power()
    check(abs(a.voltage(0.0) - 84 * 0.684) < 0.05, "open-circuit voltage")
    check(abs(a.photocurrent - 6.26) < 1e-6, "short-circuit current")
    check(abs(p_mp - 84 * 3.38) < 1.0, "peak power")
    check(abs(v_mp - 84 * 0.577) < 0.5, "voltage at peak power")


def test_the_curve_closes_on_itself() -> None:
    """current(voltage(i)) must return i, on both paths and at temperature.

    An earlier version applied the temperature shift to one path only, so the
    reference peak disagreed with the curve the plant presented.
    """
    print("consistency of the two paths")
    for temp in (0.0, 25.0, 60.0):
        a = PvArray(temperature_c=temp)
        worst = max(abs(a.current(a.voltage(i)) - i)
                    for i in (0.5, 2.0, 4.0, 6.0))
        check(worst < 1e-3, f"round trip within 1 mA at {temp:.0f} C")


def test_temperature_lowers_the_voltage() -> None:
    print("temperature")
    cold, hot = PvArray(temperature_c=25.0), PvArray(temperature_c=45.0)
    drop = cold.voltage(0.0) - hot.voltage(0.0)
    check(abs(drop - 84 * 1.8e-3 * 20) < 0.1,
          "open-circuit voltage falls by the datasheet coefficient")
    check(hot.maximum_power()[0] < cold.maximum_power()[0],
          "and peak power falls with it")
    check(abs(cold.photocurrent - hot.photocurrent) < 1e-9,
          "while the photocurrent is unchanged")


def test_irradiance_scales_the_current() -> None:
    print("irradiance")
    full, half = PvArray(irradiance=1000.0), PvArray(irradiance=500.0)
    check(abs(half.photocurrent - full.photocurrent / 2) < 1e-9,
          "photocurrent is linear in irradiance")
    check(half.voltage(0.0) < full.voltage(0.0),
          "open-circuit voltage falls logarithmically")
    dark = PvArray(irradiance=0.0)
    check(dark.maximum_power() == (0.0, 0.0), "darkness yields no power")


def test_beyond_open_circuit_is_bounded() -> None:
    """The plant transiently visits voltages the array cannot hold, and an
    unclamped exponential overflows before the answer means anything."""
    print("out of range")
    a = PvArray()
    check(a.current(80.0) < 0.0, "current reverses past open circuit")
    check(a.current(200.0) >= -10.0 * a.photocurrent - 1e-6,
          "and is bounded well beyond it")
    # The clamp must not introduce a step: an integrator crossing the region
    # would otherwise see the current jump by orders of magnitude.
    samples = [a.current(v) for v in range(58, 400, 2)]
    check(all(b <= p + 1e-9 for p, b in zip(samples, samples[1:])),
          "and falls monotonically into the clamp")


def main() -> int:
    test_reproduces_the_datasheet()
    test_the_curve_closes_on_itself()
    test_temperature_lowers_the_voltage()
    test_irradiance_scales_the_current()
    test_beyond_open_circuit_is_bounded()
    print(f"\n{'FAILURES PRESENT' if failures else 'all checks passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
