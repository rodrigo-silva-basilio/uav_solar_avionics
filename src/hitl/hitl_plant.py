"""State-space plant for the hardware-in-the-loop tests.

What this is
    The converter the firmware thinks it is driving. Three states integrated
    with RK4 at a fixed step, presenting measurements to the firmware and
    accepting a duty cycle back, in lock step.

Why not buck_plant
    src/model/buck_plant holds Vin as a constant parameter, deliberately, to
    study the open-loop step response. Without V_pv as a state there is no
    P-V curve, and without a P-V curve there is no maximum for the tracker to
    find, which is the whole point of the exercise. That module answers a
    different question and stays as it is.

The states
    i_L    inductor current [A]
    v_pv   input capacitor voltage, which is the array terminal voltage [V]
    v_bus  battery bus voltage [V]

    di_L/dt   = (d*v_pv - v_bus - R_L*i_L) / L
    dv_pv/dt  = (i_array(v_pv) - d*i_L) / C_in
    dv_bus/dt = (i_L - i_load(v_bus)) / C_out

    The averaged model: switching ripple is not represented, which is correct
    here because the firmware samples synchronously at the midpoint of the
    on-time and therefore sees the average by construction. What the model
    does not capture is the ripple's effect on the sensors, and that is
    measured on the bench rather than here.

Verification
    test_hitl_plant checks the steady state against the closed-form solution,
    checks that the operating point sits where the array model says the peak
    is, and checks that halving the step does not move the answer.
"""
from __future__ import annotations

import math
import pathlib
import re
from dataclasses import dataclass, field

from src.hitl.pv_source import PvArray

_HEADER = (pathlib.Path(__file__).resolve().parents[2]
           / "firmware" / "include" / "params.h")
_DEFINE = re.compile(r"^#define\s+(\w+)\s+([-\d.eE]+)f?\s*(?:/\*|$)", re.M)


def _define(name: str) -> float:
    """Read a numeric #define from params.h.

    Parsed rather than copied. A copied constant goes stale in silence,
    which is exactly what check_constants.py did when it kept reporting the
    old fault cooldown for a day after the header had changed.
    """
    for found, value in _DEFINE.findall(_HEADER.read_text()):
        if found == name:
            return float(value)
    raise RuntimeError(f"{name} is not a plain #define in {_HEADER}")


I_TRIP_A = _define("I_TRIP_A")


@dataclass
class PlantParams:
    """Values shared with firmware/include/params.h and cv_loop_model."""

    l_h: float = 47e-6
    c_in_f: float = 128e-6
    c_out_f: float = 470e-6
    r_l_ohm: float = 0.0231
    # The battery is stiff on the timescale of the control loop, so it is
    # modelled as a voltage source behind a resistance rather than by state
    # of charge. A HITL run is seconds; the energy model owns the days.
    v_batt_v: float = 24.0
    r_batt_ohm: float = 0.05
    # Not modelled: the body diodes. See the note in _derivatives.
    v_f_body_v: float = 0.9


@dataclass
class Plant:
    """The converter, integrated at a fixed step."""

    array: PvArray = field(default_factory=PvArray)
    params: PlantParams = field(default_factory=PlantParams)
    dt_s: float = 100e-6
    substeps: int = 10

    i_l: float = 0.0
    v_pv: float = 0.0
    v_bus: float = 24.0
    t_ind_c: float = 25.0
    t_ambient_c: float = 25.0

    # The hardware comparator: COMP1 against a DAC threshold, wired to the
    # HRTIM fault input. It latches, and it opens the stage without the
    # firmware taking part. Modelled here rather than left to the firmware
    # because that is where it lives on the board.
    i_trip_a: float = I_TRIP_A
    fault_latched: bool = False

    def __post_init__(self) -> None:
        if self.v_pv == 0.0:
            self.v_pv = self.array.voltage(0.0)
        # Stage state, set by step(). True by default so anything that
        # integrates without saying otherwise gets the switching converter.
        self._pwm_on = True

    # -- thermal ------------------------------------------------------------
    # Inductor rise from the datasheet point: 50 K at the 19.3 A rated
    # current, scaled as current squared. First order lag with a two minute
    # constant, which is the order of magnitude for a wound component of this
    # size. Not accurate enough to predict a trip temperature; accurate
    # enough to exercise the derating path.
    I_RATED_A = 19.3
    RISE_AT_RATED_K = 50.0
    TAU_THERMAL_S = 120.0

    def _thermal_step(self, dt: float) -> None:
        target = (self.t_ambient_c
                  + self.RISE_AT_RATED_K * (self.i_l / self.I_RATED_A) ** 2)
        self.t_ind_c += (target - self.t_ind_c) * dt / self.TAU_THERMAL_S

    # -- electrical ---------------------------------------------------------
    def _load_current(self, v_bus: float) -> float:
        """Current into the battery [A]. Negative means it is supplying."""
        return (v_bus - self.params.v_batt_v) / self.params.r_batt_ohm

    def _derivatives(self, i_l: float, v_pv: float, v_bus: float,
                     duty: float) -> tuple[float, float, float]:
        """Averaged derivatives of the three states.

        Deliberately without the body diodes, and the limits of that are
        worth stating rather than discovering.

        Inside the region the firmware actually operates in, they never
        conduct: the lower duty limit holds the duty at or above V_bus/V_pv,
        which is exactly the point of zero inductor current, so the current
        stays positive and the switch node stays between ground and v_pv.
        Every test in the HITL matrix runs inside that region.

        Outside it the model is not valid. Driven below the lower limit it
        reports reverse currents in the hundreds of amps, where the real
        stage would clamp through Q1's body diode within a volt; and it
        cannot reproduce the overnight condition, where the bus charges the
        input capacitor through that diode and leaves VIN near 23 V.

        An attempt to add the diode made this worse rather than better. The
        averaged model has no switch-node state, so the diode has to be
        inferred from the sign of the current, and doing that pumped charge
        into the input capacitor unopposed: v_pv ran to 441 V. Representing
        it properly needs either the switch node as a state or a
        switched-mode model, and neither is justified for a region the
        firmware is built never to enter.

        Consequence for the test matrix: case (e), panel-absent detection,
        cannot be exercised here. It belongs on the board.
        """
        p = self.params
        if self._pwm_on:
            di = (duty * v_pv - v_bus - p.r_l_ohm * i_l) / p.l_h
            dv_pv = (self.array.current(v_pv) - duty * i_l) / p.c_in_f
        else:
            # Both switches open, which is not the same circuit as zero duty
            # and cannot be inferred from it: zero duty has the low side
            # conducting for the whole period and drives the inductor to
            # hundreds of amps in reverse, while an open stage offers the
            # current no path at all.
            #
            # This is the one place the low-side body diode has to be
            # represented, and it is tractable here for the reason it was not
            # in the switching case: the stage state arrives on the wire from
            # supervisor_wants_pwm rather than being guessed from the sign of
            # a current. Any current still flowing freewheels through that
            # diode and decays; below zero the diode blocks, so it does not
            # reverse. Nothing draws from the input capacitor, so the array
            # charges it up to open circuit.
            di = ((-v_bus - p.v_f_body_v - p.r_l_ohm * i_l) / p.l_h
                  if i_l > 0.0 else 0.0)
            dv_pv = self.array.current(v_pv) / p.c_in_f
        dv_bus = (i_l - self._load_current(v_bus)) / p.c_out_f
        return di, dv_pv, dv_bus

    def _rk4(self, duty: float, dt: float) -> None:
        i, v, b = self.i_l, self.v_pv, self.v_bus
        k1 = self._derivatives(i, v, b, duty)
        k2 = self._derivatives(i + k1[0] * dt / 2, v + k1[1] * dt / 2,
                               b + k1[2] * dt / 2, duty)
        k3 = self._derivatives(i + k2[0] * dt / 2, v + k2[1] * dt / 2,
                               b + k2[2] * dt / 2, duty)
        k4 = self._derivatives(i + k3[0] * dt, v + k3[1] * dt,
                               b + k3[2] * dt, duty)
        self.i_l += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        self.v_pv += dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        self.v_bus += dt / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2])

    def clear_fault(self) -> None:
        """Clear the comparator latch, as hal_fault_clear() does.

        Level-triggered, exactly as the HRTIM fault input is: clearing
        while the condition persists simply re-latches on the next
        substep. That is the behaviour the retry policy has to survive.
        """
        self.fault_latched = False

    def step(self, duty: float, pwm_on: bool = True) -> None:
        """Advance one control period at the given duty.

        `pwm_on` is the state of the output stage, which the duty does not
        carry: the firmware reports zero duty whenever the stage is open, and
        the two are different circuits. Defaults to True so every existing
        check describes the same converter it always did.
        """
        # A latched comparator holds the stage open whatever the firmware
        # asks for. Note this opens the stage rather than forcing the duty
        # to zero: zero duty means the low side conducts, which drove the
        # inductor current to -328 A the first time this was got wrong.
        if self.fault_latched:
            pwm_on = False
        self._pwm_on = pwm_on
        dt = self.dt_s / self.substeps
        for _ in range(self.substeps):
            self._rk4(duty, dt)
            # Inside the substep, not around the loop: the comparator acts
            # in under a microsecond and the control period is a hundred.
            if self.i_l > self.i_trip_a:
                self.fault_latched = True
                pwm_on = False
                self._pwm_on = False
            if not pwm_on:
                # RK4 stages can carry the state a little past zero even
                # though the derivative is held there. The diode blocks.
                self.i_l = max(self.i_l, 0.0)
            self._thermal_step(dt)

    # -- what the firmware sees ---------------------------------------------
    def measurements(self) -> tuple[float, float, float, float, float]:
        """(v_pv, i_pv, v_bus, i_out, t_ind) as the sensors would report.

        Currents are clamped at zero because the shunt amplifiers have their
        reference at ground and cannot report a reversed current. That
        blindness is a real property of the board, not a modelling
        convenience, and the firmware's lower duty limit exists because of
        it, so the model has to reproduce it or the limit would never be
        exercised.
        """
        return (self.v_pv,
                max(self.array.current(self.v_pv), 0.0),
                self.v_bus,
                max(self.i_l, 0.0),
                self.t_ind_c)

    @property
    def array_power_w(self) -> float:
        return self.v_pv * self.array.current(self.v_pv)

    def steady_state_duty(self, i_target: float) -> float:
        """Duty that would hold a given inductor current, in steady state."""
        p = self.params
        v_bus = p.v_batt_v + p.r_batt_ohm * i_target
        return (v_bus + p.r_l_ohm * i_target) / self.v_pv


if __name__ == "__main__":
    plant = Plant()
    p_mpp, v_mpp = plant.array.maximum_power()
    print(f"array peak {p_mpp:.1f} W at {v_mpp:.2f} V\n")
    print(f"  {'t [ms]':>8}{'duty':>8}{'v_pv':>9}{'i_L':>9}"
          f"{'v_bus':>9}{'P':>9}")
    print("  " + "-" * 52)

    duty = plant.params.v_batt_v / plant.v_pv
    for k in range(2001):
        if k % 400 == 0:
            print(f"  {k*0.1:>8.1f}{duty:>8.4f}{plant.v_pv:>9.2f}"
                  f"{plant.i_l:>8.2f}A{plant.v_bus:>8.2f}"
                  f"{plant.array_power_w:>8.1f}W")
        # crude proportional walk towards the peak, just to exercise the model
        duty += 2e-5 * (plant.v_pv - v_mpp)
        duty = min(max(duty, plant.params.v_batt_v / plant.v_pv), 0.90)
        plant.step(duty)
