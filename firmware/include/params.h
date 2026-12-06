/**
 * @file params.h
 * @brief Firmware constants, in physical units, with their sources.
 *
 * No register values here: hal_board.c converts these into timer counts and
 * DAC codes. Constants marked "shared with the loop model" are checked
 * against src/analysis/cv_loop_model.py by test/test_shared_constants.py,
 * and the HITL plant reads its electrical constants from this file.
 */
#ifndef PARAMS_H
#define PARAMS_H

/* ---- Timing ------------------------------------------------------------- */

/** Switching frequency [Hz]. */
#define F_SW_HZ                 100000.0f

/** Control period [s]. Shared with the loop model as the transport delay.
 *  The phase margins in the report assume this value. */
#define CONTROL_PERIOD_S        100e-6f

/** MPPT period [s]. Set by the fastest irradiance ramp considered, 5 % per
 *  10 ms at a cloud edge. */
#define MPPT_PERIOD_S           10e-3f

/* ---- Power stage (shared with the loop model) --------------------------- */

/** Main inductor [H], Wuerth 7443783533470. */
#define L_H                     47e-6f

/** Effective input capacitance [F]: 3 x 39 uF OS-CON plus derated MLCC. */
#define CIN_F                   128e-6f

/** Battery bus [V], 6S Li-ion nominal. */
#define VBUS_V                  24.0f

/** Total series resistance of the inductor branch at temperature [Ohm]:
 *  DCR at 80 C 14.6 m, output shunt 2.0 m, duty-weighted Rds_on 4.5 m,
 *  copper and vias 2.0 m. Range 21.6 to 26.0 m. */
#define RL_OHM                  0.0231f

/* ---- Sense chain -------------------------------------------------------- */

/** Panel voltage divider. Full scale 3.3 / 0.0476 = 69.3 V against a Voc of
 *  64.3 V at -20 C. */
#define V_PV_DIVIDER            0.0476f
#define V_PV_SCALE              (1.0f / V_PV_DIVIDER)

/** Bus voltage divider. Full scale 39.6 V against 25.2 V fully charged. */
#define V_BUS_DIVIDER           0.0833f
#define V_BUS_SCALE             (1.0f / V_BUS_DIVIDER)

/** Panel current: 5 mOhm shunt, INA240A2 (gain 50). 0.25 V/A, full scale
 *  13.2 A against an array Isc of 6.26 A. */
#define I_PV_SHUNT_OHM          5e-3f
#define I_PV_GAIN               50.0f
#define I_PV_SCALE              (1.0f / (I_PV_SHUNT_OHM * I_PV_GAIN))

/** Output current: 2 mOhm shunt, INA240A2 (gain 50). 0.1 V/A. The amplifier
 *  output saturates 0.05 to 0.2 V below its supply, which ends the linear
 *  range at 31 to 32.5 A, above the 22 A trip. With REF at ground, a reverse
 *  inductor current reads as zero (see D_MIN_MARGIN). */
#define I_OUT_SHUNT_OHM         2e-3f
#define I_OUT_GAIN              50.0f
#define I_OUT_SCALE             (1.0f / (I_OUT_SHUNT_OHM * I_OUT_GAIN))

/** Inductor NTC, lower leg of a divider under 10 kOhm (R17) to 3V3_A,
 *  10 kOhm at 25 C. Beta 3950 K matches the divider design points (1.65 V at
 *  25 C, 0.22 V at 100 C). To be confirmed against the datasheet of the part
 *  fitted. */
#define NTC_R_TOP_OHM           10000.0f
#define NTC_R25_OHM             10000.0f
#define NTC_BETA_K              3950.0f

/** ADC: 12 bit, VREF+ = VDDA = 3.3 V. Every scale above assumes this. */
#define ADC_VREF_V              3.3f
#define ADC_COUNTS              4096.0f
#define ADC_LSB_V               (ADC_VREF_V / ADC_COUNTS)

/** Power below which two readings carry no gradient [W]: two current LSB
 *  (3.2 mA each) at the top of the reference range, about 0.40 W. Taken at
 *  V_REF_MAX_V because the threshold matters most near open circuit. */
#define P_ZERO_W                (2.0f * ADC_LSB_V * I_PV_SCALE * V_REF_MAX_V)

/* ---- Control gains ------------------------------------------------------ */

/** CV integrator gain [duty/(V s)]. Shared with the loop model:
 *  omega_c / |P(0)| at the MPP, for a 100 Hz crossover. P(0) < 0, hence the
 *  error is formed as (v_pv - reference) in control.c. */
#define KI_CV                   6.54422f
#define KI_CV_PER_CYCLE         (KI_CV * CONTROL_PERIOD_S)

/** CC integrator gain [duty/(A s)]: omega_c / |di_L/dd| for a 500 Hz
 *  crossover. tools/cold_start.py shows the cold start stalls at 0.1 times
 *  this value and below and completes from 0.2 times upwards. A smaller gain
 *  is therefore not the safe side. */
#define KI_CC                   9.66399f
#define KI_CC_PER_CYCLE         (KI_CC * CONTROL_PERIOD_S)

/** Notch on the LC resonance at the MPP (shared with the loop model). The
 *  loop has 8.4 dB of gain margin without it. */
#define NOTCH_F0_HZ             1040.0f
#define NOTCH_ZETA_Z            0.010f
#define NOTCH_ZETA_P            0.20f

/** Headroom of the integrator ceiling above the applied duty. Results are
 *  the same for any value from 0.0 to 0.5. */
#define AW_MARGIN               0.1f

/* ---- Duty limits -------------------------------------------------------- */

/** Upper duty limit, below one so the bootstrap capacitor keeps refreshing. */
#define D_MAX                   0.90f

/** Margin above V_bus/V_pv in the lower duty limit. The limit only has to
 *  stop the inductor current reversing. A margin m commands a steady current
 *  of m*V_pv/R_L: 0.01 would already ask for about 21 A at the nominal point,
 *  past the 14 A limit. Analysis in tools/cold_start.py
 *  and in the report (control chapter). */
#define D_MIN_MARGIN            0.0f

/* ---- MPPT --------------------------------------------------------------- */

/** P&O step [V], 0.39 % of Voc. */
#define MPPT_STEP_V             0.25f

/** Lower reference limit [V]. Below V_bus/D_MAX (28.0 V with a charged pack)
 *  the duty limits meet and the loop has no authority. 30 V leaves 2 V of
 *  margin. Since the true limit moves with the bus (22.2 to 28.0 V), a
 *  dynamic limit would recover a little range. */
#define V_REF_MIN_V             30.0f

/** Upper reference limit [V], below the cold Voc of 64.3 V and above every
 *  MPP in the operating envelope. */
#define V_REF_MAX_V             62.0f

/** Global sweep step [V]. Coarse: the sweep only picks the tallest peak and
 *  P&O refines it. 33 points over the range. */
#define MPPT_SWEEP_STEP_V       1.0f

/** Tracker periods held at each sweep point. Since the CV loop settles in
 *  20.8 ms at low irradiance, the sample is taken after four 10 ms periods
 *  (40 ms). A full sweep is 1 + 33 x 4 = 133 periods, 1.33 s. */
#define MPPT_SWEEP_DWELL        4u

/** Interval between global sweeps [s]. Periodic, because a drop in array
 *  power looks the same whether it comes from a wrong peak or from less sun.
 *  The cost is 1.33 s in 600, 0.07 % of the seven-day harvest
 *  (src/analysis/sweep_cost.py). Overridable at compile time for tests. */
#ifndef SWEEP_INTERVAL_S
#define SWEEP_INTERVAL_S        600.0f
#endif

/* ---- Protection --------------------------------------------------------- */

/** CC loop current limit [A]. */
#define I_LIMIT_A               14.0f

/** Hardware trip [A]: COMP1 against DAC3, into the HRTIM fault input. */
#define I_TRIP_A                22.0f
#define I_TRIP_V                (I_TRIP_A * I_OUT_SHUNT_OHM * I_OUT_GAIN)

/** Dead time [s]. Starting value, set on the bench from the gate waveforms. */
#define DEAD_TIME_S             100e-9f

/** Panel-absent detection. At night Q1's body diode holds VIN near 23 V,
 *  above the 18 V UVLO. Voltage and current must therefore both be low for
 *  ABSENT_HOLD_S. */
#define V_PV_ABSENT_V           30.0f
#define I_PV_ABSENT_A           0.1f
#define ABSENT_HOLD_S           5.0f

/** Fault retries. The converter latches off on the FAULT_MAX_RETRIES-th
 *  consecutive fault. The count resets only after FAULT_HEALTHY_S of clean
 *  running, long compared with the ~1 s restart cycle. */
#define FAULT_COOLDOWN_S        0.5f
#define FAULT_MAX_RETRIES       5
#define FAULT_HEALTHY_S         60.0f

/* ---- Thermal ------------------------------------------------------------ */

/** Inductor NTC thresholds [degC]. The current limit derates linearly from
 *  T_DERATE_START_C to T_DERATE_END_C, then faults. The inductor is rated to
 *  125 C including self-heating. With its datasheet rise of 50 K at 19.3 A,
 *  14 A at 40 C ambient gives about 66 C and the ramp does not engage in
 *  normal operation. The MOSFET and LM5164 junctions are not measured, and
 *  these thresholds are a proxy until the thermal test on the board. */
#define T_DERATE_START_C        90.0f
#define T_DERATE_END_C          110.0f
#define T_FAULT_C               110.0f

/** Overtemperature clears at this temperature, 20 K of hysteresis. */
#define T_RESUME_C              T_DERATE_START_C

/** Plausible NTC range [degC]. A short reads about 630 C and an open trace
 *  about -95 C. Outside the band the sensor is flagged and the limit stays
 *  at nominal, since at 14 A the inductor stays well below 125 C even at
 *  60 C ambient. */
#define T_SENSOR_MIN_C          -40.0f
#define T_SENSOR_MAX_C          150.0f

#endif /* PARAMS_H */
