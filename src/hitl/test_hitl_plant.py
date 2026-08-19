"""Checks on the HITL plant, against closed-form answers where they exist.

A plant model that integrates smoothly and produces plausible numbers is the
most dangerous kind of wrong: nothing fails, and every result downstream is
quietly off. These check against solutions that can be written down rather
than against the model's own output.

    PYTHONPATH=. python -m src.hitl.test_hitl_plant
"""
from __future__ import annotations

import math

from src.hitl.hitl_plant import Plant, PlantParams
from src.hitl.pv_source import PvArray

failures = 0


def check(condition: bool, what: str, detail: str = "") -> None:
    global failures
    print(f"  {what:<52} {'ok' if condition else 'FAIL'}  {detail}")
    failures += not condition


def settle(plant: Plant, duty: float, seconds: float = 0.5) -> None:
    for _ in range(int(seconds / plant.dt_s)):
        plant.step(duty)


def test_steady_state_matches_the_closed_form() -> None:
    """At a fixed duty the plant must land where the algebra says.

    Three equations, no integration: the array current equals the input
    current, the inductor equation balances, and the battery takes what is
    left.
    """
    print("steady state against algebra")
    for duty in (0.48, 0.50, 0.52):
        plant = Plant()
        settle(plant, duty, 1.0)
        p = plant.params

        # Inductor: d*v_pv = v_bus + R_L*i_L
        residual = duty * plant.v_pv - plant.v_bus - p.r_l_ohm * plant.i_l
        check(abs(residual) < 1e-3,
              f"inductor balance at duty {duty:.2f}",
              f"residual {residual:+.2e} V")

        # Input node: the array supplies the average input current d*i_L
        node = plant.array.current(plant.v_pv) - duty * plant.i_l
        check(abs(node) < 1e-4,
              f"input node balance at duty {duty:.2f}",
              f"residual {node:+.2e} A")

        # Output node: the inductor current all goes to the battery
        load = (plant.v_bus - p.v_batt_v) / p.r_batt_ohm
        check(abs(plant.i_l - load) < 1e-4,
              f"output node balance at duty {duty:.2f}",
              f"residual {plant.i_l-load:+.2e} A")


def test_power_conservation() -> None:
    """What the array delivers must equal what the battery takes plus losses."""
    print("power conservation")
    plant = Plant()
    settle(plant, 0.50, 1.0)
    p = plant.params

    p_in = plant.v_pv * plant.array.current(plant.v_pv)
    p_loss = p.r_l_ohm * plant.i_l ** 2
    p_batt = p.v_batt_v * plant.i_l + p.r_batt_ohm * plant.i_l ** 2
    check(abs(p_in - p_loss - p_batt) / p_in < 1e-5,
          "input equals output plus inductor loss",
          f"{p_in:.3f} vs {p_loss+p_batt:.3f} W")


def test_operating_point_can_reach_the_peak() -> None:
    """The duty that holds V_mpp must produce the array's peak power.

    This checks the plant against the array model rather than against itself:
    if the two disagreed, the tracker would be scored against a peak the
    plant cannot present.
    """
    print("the peak is reachable")
    for irradiance in (1000.0, 400.0, 100.0):
        array = PvArray(irradiance=irradiance)
        p_mpp, v_mpp = array.maximum_power()
        plant = Plant(array=array)

        # Duty that puts the array at V_mpp, solved rather than searched.
        i_mpp = array.current(v_mpp)
        p = plant.params
        i_l = 0.0
        for _ in range(60):                     # d*i_L = i_mpp, iterate
            v_bus = p.v_batt_v + p.r_batt_ohm * i_l
            duty = (v_bus + p.r_l_ohm * i_l) / v_mpp
            i_l = i_mpp / duty if duty > 0 else 0.0
        settle(plant, duty, 1.0)

        rel = abs(plant.array_power_w - p_mpp) / p_mpp
        check(rel < 2e-3, f"reaches the peak at {irradiance:.0f} W/m2",
              f"{plant.array_power_w:.2f} of {p_mpp:.2f} W")


def test_integration_has_converged() -> None:
    """Halving the step must not move the answer."""
    print("integration convergence")
    results = {}
    for substeps in (2, 5, 10, 40):
        plant = Plant(substeps=substeps)
        settle(plant, 0.50, 0.5)
        results[substeps] = (plant.v_pv, plant.i_l)

    ref_v, ref_i = results[40]
    for substeps in (2, 5, 10):
        v, i = results[substeps]
        check(abs(v - ref_v) < 1e-4 and abs(i - ref_i) < 1e-4,
              f"{substeps} substeps agrees with 40",
              f"dv {v-ref_v:+.2e}, di {i-ref_i:+.2e}")


def test_sensors_cannot_report_reverse_current() -> None:
    """The shunt amplifiers sit at ground reference and clamp at zero.

    This is a property of the board, not a modelling convenience: the
    firmware's lower duty limit exists precisely because of it, so a model
    that reported negative current would let that limit go untested.
    """
    print("sensor blindness to reverse current")
    plant = Plant()
    settle(plant, 0.50, 0.5)
    settle(plant, 0.30, 0.02)                   # duty far below V_bus/V_pv

    check(plant.i_l < -0.5, "the current really does reverse",
          f"i_L {plant.i_l:.2f} A")
    check(plant.measurements()[3] == 0.0, "but the sensor reports zero")


def test_thermal_rise_matches_the_datasheet() -> None:
    """At rated current the inductor must settle at the datasheet rise."""
    print("thermal model")
    plant = Plant()
    plant.i_l = plant.I_RATED_A
    for _ in range(int(900.0 / plant.dt_s)):     # 15 minutes
        plant._thermal_step(plant.dt_s)
        plant.i_l = plant.I_RATED_A              # hold the current
    rise = plant.t_ind_c - plant.t_ambient_c
    check(abs(rise - plant.RISE_AT_RATED_K) < 0.5,
          "50 K rise at 19.3 A", f"{rise:.2f} K")

    plant = Plant()
    plant.i_l = 14.0
    for _ in range(int(900.0 / plant.dt_s)):
        plant._thermal_step(plant.dt_s)
        plant.i_l = 14.0
    rise = plant.t_ind_c - plant.t_ambient_c
    expected = 50.0 * (14.0 / 19.3) ** 2
    check(abs(rise - expected) < 0.5, "square law at 14 A",
          f"{rise:.2f} K, expected {expected:.2f}")


def test_open_circuit_and_darkness() -> None:
    """Degenerate conditions must stay finite and physical.

    Darkness does not collapse v_pv to zero, which was the naive expectation.
    With no array current the input node settles wherever d*v_pv equals v_bus,
    because the capacitor has nothing discharging it. On the real board the
    body diodes would pull it to roughly v_bus minus a drop, and the model
    does not have them: see the note in Plant._derivatives.
    """
    print("degenerate conditions")
    plant = Plant()
    settle(plant, 0.0, 0.1)
    check(abs(plant.v_pv - plant.array.voltage(0.0)) < 0.5,
          "zero duty leaves the array at open circuit",
          f"{plant.v_pv:.2f} V")

    # The comparator is out of the way here on purpose. Starting at zero
    # volts into a 24 V bus at a fixed duty is an LC ring, and its return
    # swing passes 22 A: on the board the comparator would trip, and it
    # would be right to. The firmware never commands this region -- the
    # dynamic lower duty limit exists to keep it out -- so what is under
    # test here is the equations, not the protection.
    for duty in (0.4, 0.5, 0.6):
        dark = Plant(array=PvArray(irradiance=0.0), i_trip_a=math.inf)
        settle(dark, duty, 0.2)
        expected = dark.params.v_batt_v / duty
        check(abs(dark.v_pv - expected) < 0.5 and abs(dark.i_l) < 0.01,
              f"darkness settles at v_bus/duty at {duty:.1f}",
              f"{dark.v_pv:.2f} V, expected {expected:.2f}")


def test_hardware_comparator() -> None:
    """COMP1 against the DAC threshold, wired to the HRTIM fault input.

    It latches and it opens the stage without the firmware taking part, so
    the model has to reproduce both. The retry policy in the supervisor is
    written against this behaviour and cannot be exercised without it.
    """
    print("hardware comparator")
    plant = Plant()
    settle(plant, 0.50, 0.2)
    check(not plant.fault_latched, "quiet at the nominal operating point",
          f"i_L {plant.i_l:.2f} A")

    plant.step(0.95, True)
    check(plant.fault_latched, "trips on a duty step to 0.95")
    check(plant.i_l < 1.0, "and the stage opens",
          f"i_L {plant.i_l:.2f} A")

    plant.clear_fault()
    plant.step(0.95, True)
    check(plant.fault_latched, "re-latches while the demand persists")

    plant.clear_fault()
    plant.step(0.50, True)
    check(not plant.fault_latched, "stays clear once the demand is sane")


def main() -> int:
    test_steady_state_matches_the_closed_form()
    test_power_conservation()
    test_operating_point_can_reach_the_peak()
    test_integration_has_converged()
    test_sensors_cannot_report_reverse_current()
    test_thermal_rise_matches_the_datasheet()
    test_open_circuit_and_darkness()
    test_hardware_comparator()
    print(f"\n{'FAILURES PRESENT' if failures else 'all checks passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
