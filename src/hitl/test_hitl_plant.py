"""Checks on the HITL plant, against closed-form answers where they exist.

A plant model that integrates smoothly and produces plausible numbers is the
most dangerous kind of wrong: nothing fails, and every result downstream is
quietly off. These check against solutions that can be written down rather
than against the model's own output.

    PYTHONPATH=. python -m src.hitl.test_hitl_plant
"""
from __future__ import annotations

import math

import numpy as np

from src.analysis import cv_loop_model as m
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


def test_poles_match_the_control_model() -> None:
    """The last independent check: does this plant have the poles the
    control column designed against?

    Everything else here tests the plant against itself or against algebra
    taken from the same three equations. This compares it with a separate
    description of the same converter -- src/analysis/cv_loop_model.py --
    written for a different purpose and never reconciled with it. Two
    descriptions of one circuit that nobody cross-checks is documented debt;
    this pays it.

    The control model has two states, v_pv and i_L, with the bus assumed
    stiff. This plant has three. So the check is twofold: two of the three
    eigenvalues must be the LC pair the control model predicts, and the
    third -- the bus -- must sit far enough away that treating it as stiff
    was fair. If the second half fails, the phase margins are describing a
    converter that does not exist.
    """
    print("poles against the control model")

    duty = 0.512
    base = Plant(i_trip_a=math.inf)
    settle(base, duty, 0.2)
    x0 = np.array([base.v_pv, base.i_l, base.v_bus])

    def one_step(x: np.ndarray) -> np.ndarray:
        p = Plant(i_trip_a=math.inf)
        p.v_pv, p.i_l, p.v_bus = float(x[0]), float(x[1]), float(x[2])
        p.step(duty, True)
        return np.array([p.v_pv, p.i_l, p.v_bus])

    jac = np.zeros((3, 3))
    for j in range(3):
        h = 1e-6 * max(abs(x0[j]), 1.0)
        e = np.zeros(3)
        e[j] = h
        jac[:, j] = (one_step(x0 + e) - one_step(x0 - e)) / (2 * h)

    discrete = np.linalg.eigvals(jac)
    continuous = np.log(discrete.astype(complex)) / base.dt_s

    # Small-signal conductance of the array at the operating point, by
    # difference on the same curve the plant integrates.
    h = 1e-4
    g = -(base.array.current(base.v_pv + h)
          - base.array.current(base.v_pv - h)) / (2 * h)

    # Denominator of P(s) in cv_loop_model, with Y(s) = s*CIN.
    #
    # Two versions of it, and the difference is the finding. cv_loop_model
    # assumes a stiff bus, so the inductor branch carries R_L alone. It is
    # not stiff at the LC resonance: 1/(w*C_out) is 0.32 ohm there against
    # r_batt at 0.05, so the battery resistance dominates the bus impedance
    # and the branch really carries R_L + r_batt, which is 3.2 times more
    # resistive damping.
    #
    # So the plant is checked against the augmented model, and the stiff-bus
    # one is checked for being conservative rather than for being right.
    def wn_zeta(r):
        a2 = m.L * m.CIN
        a1 = m.CIN * r + g * m.L
        a0 = g * r + duty ** 2
        return math.sqrt(a0 / a2), a1 / (2 * math.sqrt(a2 * a0))

    wn, zeta = wn_zeta(m.RL_TYP + Plant().params.r_batt_ohm)
    _, zeta_stiff = wn_zeta(m.RL_TYP)

    order = np.argsort(np.abs(continuous.real))
    lc = continuous[order[:2]]
    bus = continuous[order[2]]

    wn_num = float(np.mean(np.abs(lc)))
    zeta_num = float(-np.mean(lc.real) / wn_num)

    check(abs(wn_num - wn) / wn < 0.05,
          "resonant frequency agrees within 5 per cent",
          f"{wn_num / (2 * math.pi):.1f} Hz, model {wn / (2 * math.pi):.1f} Hz")
    check(abs(zeta_num - zeta) / zeta < 0.05,
          "damping agrees within 5 per cent",
          f"{zeta_num:.4f}, model {zeta:.4f}")
    check(zeta_stiff < zeta_num,
          "and the stiff-bus model errs on the safe side",
          f"stiff bus {zeta_stiff:.4f} against {zeta_num:.4f} actual, so the "
          f"phase margins are conservative")

    separation = abs(bus.real) / wn_num
    check(separation > 3.0,
          "the bus pole is separated enough to call the bus stiff",
          f"{abs(bus.real) / (2 * math.pi):.0f} Hz, {separation:.1f}x the "
          f"LC pair")


def main() -> int:
    test_steady_state_matches_the_closed_form()
    test_power_conservation()
    test_operating_point_can_reach_the_peak()
    test_integration_has_converged()
    test_sensors_cannot_report_reverse_current()
    test_thermal_rise_matches_the_datasheet()
    test_open_circuit_and_darkness()
    test_hardware_comparator()
    test_poles_match_the_control_model()
    print(f"\n{'FAILURES PRESENT' if failures else 'all checks passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
