"""Averaged plant of the buck stage for the HITL runs.

Three states, integrated with fixed-step RK4 and exchanged with the firmware
once per control period:

    di_L/dt   = (d*v_pv - v_bus - R_L*i_L) / L
    dv_pv/dt  = (i_array(v_pv) - d*i_L) / C_in
    dv_bus/dt = (i_L - i_batt(v_bus)) / C_out

src/model/buck_plant holds V_in constant for the open-loop step response.
Here v_pv has to be a state, otherwise there is no P-V curve and nothing for
the tracker to find.

Switching ripple is not modelled. Since the ADC samples at the middle of
the on-time, the firmware sees the average anyway.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from src.hitl.pv_source import PvArray
from src.utils.params_h import define as _define

I_TRIP_A = _define("I_TRIP_A")


@dataclass
class PlantParams:
    """Converter values. Those the firmware also uses are read from params.h."""

    l_h: float = _define("L_H")
    c_in_f: float = _define("CIN_F")
    c_out_f: float = 470e-6
    r_l_ohm: float = _define("RL_OHM")
    # The battery is a voltage source behind a resistance. State of charge
    # does not move in a HITL run of seconds. The energy model covers it.
    v_batt_v: float = _define("VBUS_V")
    r_batt_ohm: float = 0.05
    # Low-side body diode, used only while the stage is open.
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

    # COMP1 against the DAC threshold, wired to the HRTIM fault input. It
    # latches and opens the stage without the firmware, hence it is modelled
    # in the plant.
    i_trip_a: float = I_TRIP_A
    fault_latched: bool = False

    def __post_init__(self) -> None:
        if self.v_pv == 0.0:
            self.v_pv = self.array.voltage(0.0)
        self._pwm_on = True

    # -- thermal ------------------------------------------------------------
    # Inductor rise of 50 K at the 19.3 A rated current (datasheet), scaled
    # with I^2, behind a first-order lag of two minutes. Enough to exercise
    # the derating path, but not to predict a trip temperature.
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

        While switching, the body diodes are not modelled. The lower duty
        limit holds d >= V_bus/V_pv, which keeps i_L positive, and they never
        conduct. Below that limit the model is invalid: it gives reverse
        currents of hundreds of amps where the real stage would clamp through
        Q1's body diode, and it cannot show the bus charging C_in at night.
        Inferring the diode from the sign of i_L without a switch-node state
        makes v_pv run away. Panel-absent detection (case (e)) is therefore
        left to the board.
        """
        p = self.params
        if self._pwm_on:
            di = (duty * v_pv - v_bus - p.r_l_ohm * i_l) / p.l_h
            dv_pv = (self.array.current(v_pv) - duty * i_l) / p.c_in_f
        else:
            # Both switches open. Zero duty would keep the low side on.
            # Remaining current freewheels through the low-side body diode
            # and decays to zero, and the diode blocks reverse current. The
            # stage state comes from the firmware.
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

        Level-triggered like the HRTIM fault input: if the overcurrent is
        still there it re-latches on the next substep.
        """
        self.fault_latched = False

    def step(self, duty: float, pwm_on: bool = True) -> None:
        """Advance one control period at the given duty.

        `pwm_on` is the stage state. The firmware reports zero duty whenever
        the stage is open, and the two are different circuits.
        """
        # A latched comparator opens the stage, whatever the firmware asks.
        # Forcing zero duty instead would turn the low side on.
        if self.fault_latched:
            pwm_on = False
        self._pwm_on = pwm_on
        dt = self.dt_s / self.substeps
        for _ in range(self.substeps):
            self._rk4(duty, dt)
            # Checked every substep: the comparator acts in well under a
            # microsecond, against a 100 us control period.
            if self.i_l > self.i_trip_a:
                self.fault_latched = True
                pwm_on = False
                self._pwm_on = False
            if not pwm_on:
                # RK4 can carry i_L slightly below zero. The diode blocks it.
                self.i_l = max(self.i_l, 0.0)
            self._thermal_step(dt)

    # -- what the firmware sees ---------------------------------------------
    def measurements(self) -> tuple[float, float, float, float, float]:
        """(v_pv, i_pv, v_bus, i_out, t_ind) as the sensors would report.

        Currents are clamped at zero: the shunt amplifiers are referenced to
        ground and cannot read a reverse current. The firmware's lower duty
        limit exists because of this, and the model has to reproduce it.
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
        # A crude proportional walk towards the peak, to exercise the model.
        duty += 2e-5 * (plant.v_pv - v_mpp)
        duty = min(max(duty, plant.params.v_batt_v / plant.v_pv), 0.90)
        plant.step(duty)
