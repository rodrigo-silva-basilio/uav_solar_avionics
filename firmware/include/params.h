/**
 * @file params.h
 * @brief Every constant the firmware needs, with where each one came from.
 *
 * Physical quantities only. No register values, no counter reloads, no DAC
 * codes: hal_board.c owns the arithmetic that turns these into hardware, and
 * it is the only file allowed to know an STM32 is involved. hal_hitl.c
 * includes this same header and has no timer at all.
 *
 * Values marked "shared with the plant model" are cross-checked against
 * src/analysis/cv_loop_model.py by firmware/test/test_shared_constants.py.
 * Change one side and that test fails, which is the point.
 */
#ifndef PARAMS_H
#define PARAMS_H

/* -------------------------------------------------------------------------
 * Timing
 * ---------------------------------------------------------------------- */

/** Switching frequency [Hz]. Sets the inductor ripple and the loop area. */
#define F_SW_HZ                 100000.0f

/** Control period [s]. Shared with the plant model as TD.
 *  Not a free choice: the phase margins were computed with this transport
 *  delay, so moving it invalidates the margin table in the control guide. */
#define CONTROL_PERIOD_S        100e-6f

/** MPPT perturbation period [s]. The hard case is a cloud edge at 5 % per
 *  10 ms, which is what sets this rather than any settling requirement. */
#define MPPT_PERIOD_S           10e-3f

/* -------------------------------------------------------------------------
 * Power stage. Shared with the plant model.
 * ---------------------------------------------------------------------- */

/** Main inductor [H]. Wuerth 7443783533470. */
#define L_H                     47e-6f

/** Effective input bank [F]: 3 x 39 uF OS-CON plus derated MLCC. */
#define CIN_F                   128e-6f

/** Battery bus [V]. 6S12P Li-ion, nominal. */
#define VBUS_V                  24.0f

/** Series resistance of the whole inductor branch [Ohm], at temperature.
 *  Not the winding DCR alone: DCR at 80 C 14.6 m, output shunt 2.0 m,
 *  duty-weighted Rds_on 4.5 m, copper and vias 2.0 m. Band 21.6 to 26.0. */
#define RL_OHM                  0.0231f

/* -------------------------------------------------------------------------
 * Sense chain. Volts at the ADC pin to physical units.
 * ---------------------------------------------------------------------- */

/** Panel voltage divider ratio. Full scale is 3.3 / 0.0476 = 69.3 V against
 *  a worst-case Voc of 64.3 V at -20 C: only 7 % of headroom, so the reading
 *  clips before the MOSFETs are anywhere near their 100 V rating. */
#define V_PV_DIVIDER            0.0476f
#define V_PV_SCALE              (1.0f / V_PV_DIVIDER)

/** Bus voltage divider ratio. Full scale 39.6 V against 25.2 V charged. */
#define V_BUS_DIVIDER           0.0833f
#define V_BUS_SCALE             (1.0f / V_BUS_DIVIDER)

/** Panel current: 5 mOhm shunt into an INA240A2 at gain 50.
 *  0.25 V per amp, full scale 13.2 A against an array Isc of 6.26 A. */
#define I_PV_SHUNT_OHM          5e-3f
#define I_PV_GAIN               50.0f
#define I_PV_SCALE              (1.0f / (I_PV_SHUNT_OHM * I_PV_GAIN))

/** Output current: 2 mOhm shunt into an INA240A2 at gain 50.
 *  0.1 V per amp, full scale 33 A. Unidirectional: REF is at ground, so a
 *  reversed inductor current reads as zero rather than as negative. That is
 *  what D_MIN_MARGIN below exists to prevent. */
#define I_OUT_SHUNT_OHM         2e-3f
#define I_OUT_GAIN              50.0f
#define I_OUT_SCALE             (1.0f / (I_OUT_SHUNT_OHM * I_OUT_GAIN))

/** Inductor NTC: lower leg of a divider under a 10 kOhm resistor (R17) to
 *  3V3_A, 10 kOhm at 25 C. Beta from the divider design points in the board
 *  guide, 1.65 V at 25 C and 0.22 V at 100 C, which a beta of 3950 K
 *  reproduces (0.215 V); 3435 K would give 0.30 V. CONFIRM against the
 *  datasheet of the NTC part in the BOM: the derating thresholds below are
 *  only as good as this curve. */
#define NTC_R_TOP_OHM           10000.0f
#define NTC_R25_OHM             10000.0f
#define NTC_BETA_K              3950.0f

/** ADC reference and resolution. Both were implicit in the full-scale
 *  figures quoted above and in nothing else, which is how a value the
 *  conclusions depend on ends up in prose rather than in code. The G474 runs
 *  its ADCs at 12 bits, and VREF+ comes from VDDA on the Nucleo through a
 *  solder bridge; the board must supply the same 3.3 V or every scale above
 *  is wrong. */
#define ADC_VREF_V              3.3f
#define ADC_COUNTS              4096.0f
#define ADC_LSB_V               (ADC_VREF_V / ADC_COUNTS)

/** Below this the array is not delivering anything a measurement could
 *  resolve, so a difference between two such readings carries no gradient.
 *  One current LSB is 3.2 mA. Power is v_pv * i_pv, so one LSB is worth
 *  most at the top of the reference range, 0.20 W at V_REF_MAX_V, and two
 *  LSB there, 0.40 W, gives margin without approaching any power the
 *  tracker should be chasing. Derived, not chosen: the alternative is a
 *  threshold picked by eye, which is the failure this file has already
 *  been bitten by twice.
 *
 *  An earlier version scaled by VBUS_V instead. That came to 0.15 W, which
 *  is not two LSB at any panel voltage: it is one LSB at 48 V and less than
 *  one near open circuit, which is exactly where the threshold has to hold,
 *  since the open-circuit trap it guards against is a question of a single
 *  count of noise on the current. */
#define P_ZERO_W                (2.0f * ADC_LSB_V * I_PV_SCALE * V_REF_MAX_V)

/* -------------------------------------------------------------------------
 * Control gains
 * ---------------------------------------------------------------------- */

/** CV integrator gain [duty per volt per second]. Shared with the plant
 *  model: omega_c / |P(0)| at the MPP, placing crossover at 100 Hz.
 *  Sign convention: P(0) < 0, so more duty pulls the panel voltage down and
 *  the error is formed as (v_pv - reference), not the other way round. Get
 *  this backwards and the operating point runs to Voc in milliseconds while
 *  looking exactly like a hardware fault. */
#define KI_CV                   6.54422f
#define KI_CV_PER_CYCLE         (KI_CV * CONTROL_PERIOD_S)

/** CC integrator gain [duty per amp per second]. Same convention:
 *  omega_c / |di_L/dd| at 500 Hz, where |di_L/dd| = V_pv / (omega_c * L).
 *  Sized deliberately rather than chosen conservatively: below a threshold
 *  of roughly 0.3 to 1.0 the cold start stalls whatever the anti-windup
 *  policy, so a cautious small value is the failure mode, not the safe one. */
#define KI_CC                   9.66399f
#define KI_CC_PER_CYCLE         (KI_CC * CONTROL_PERIOD_S)

/** Notch on the LC resonance at the MPP. Shared with the plant model.
 *  Insurance rather than a requirement: margin without it is already 8.4 dB.
 *  The zero damping is very light, so the notch is only about 21 Hz wide and
 *  bilinear discretisation must prewarp, or it lands near 1080 Hz and does
 *  nothing at all while still costing cycles. */
#define NOTCH_F0_HZ             1040.0f
#define NOTCH_ZETA_Z            0.010f
#define NOTCH_ZETA_P            0.20f

/** Anti-windup headroom above the applied duty [duty].
 *  The inactive integrator is capped here, not reconstructed. Bumpless
 *  reconstruction makes the loops alternate every cycle and the cold start
 *  stall. Swept from 0.0 to 0.5 with identical results: the ceiling is what
 *  works, the margin is not the active ingredient. */
#define AW_MARGIN               0.1f

/* -------------------------------------------------------------------------
 * Duty limits
 * ---------------------------------------------------------------------- */

/** Upper duty limit. Below one so the bootstrap capacitor keeps refreshing. */
#define D_MAX                   0.90f

/** Headroom above V_bus/V_pv. Zero, and that is the correct value rather
 *  than a compromise: the limit exists to stop the duty falling below the
 *  point of zero inductor current, not to command any current of its own.
 *
 *  A margin of m commands a steady-state current of m*V_pv/R_L, so the old
 *  value of 0.01 asked for 20.8 A at the nominal operating point and 27.7 A
 *  near open circuit, past both the 14 A loop limit and the 22 A hardware
 *  trip. Worse, d_min depends on V_pv and raising duty lowers V_pv, so the
 *  limit fed itself: cold start ran away to D_MAX and settled at 59 per cent
 *  of available power, at every irradiance and every value of KI_CC. Once
 *  d_min passes D_MAX the clamp saturates and the current reverses, which is
 *  what the limit existed to prevent: a step from 1000 to 100 W/m2 produced
 *  -4.7 A.
 *
 *  A fixed non-zero margin cannot work. It must exceed measurement noise and
 *  stay below R_L*i_L,MPP/V_pv, and at 100 W/m2 that upper bound is 1.5 ADC
 *  counts. The interval is empty.
 *
 *  See cold_start_analysis.md in the project notes and tools/cold_start.py.
 */
#define D_MIN_MARGIN            0.0f

/* -------------------------------------------------------------------------
 * MPPT
 * ---------------------------------------------------------------------- */

/** Perturbation step [V]. 0.39 % of Voc, inside the usual sub-1 % guidance. */
#define MPPT_STEP_V             0.25f

/** Lower reference limit [V].
 *
 *  Derived from the duty headroom, not chosen. Below V_bus/D_MAX the lower
 *  duty clamp meets the upper one and the converter loses authority: at
 *  25.2 V and D_MAX 0.90 that is 28.0 V, where the current at D_MAX is
 *  exactly zero. 30 V keeps the loop clear of it with 2 V to spare.
 *
 *  An earlier justification read "only bites below 20 W/m2, where the array
 *  gives 3.6 W". That was computed on a uniform array and does not hold
 *  under partial shading: with bypass groups aligned to the panels, the
 *  global peak sits at 30.0 V at 45 C and 26.2 V at 60 C with the array
 *  still delivering 187 W. The duty-headroom argument is the one that
 *  survives; see constants_check.md section 1 in the project notes.
 *
 *  The true limit moves with the bus, from 22.2 V at the 6S floor to 28.0 V
 *  charged, so this fixed value spends up to 5.8 V of headroom. Making it
 *  dynamic is not done until case (c) shows the clamp actually bites in
 *  firmware.
 */
#define V_REF_MIN_V             30.0f

/** Upper reference limit [V]. Below Voc at -20 C (64.3 V), so it is always
 *  reachable, and above the highest MPP in the envelope. */
#define V_REF_MAX_V             62.0f

/** Global sweep step [V].
 *
 *  Coarse on purpose. The sweep only has to say which hill is tallest;
 *  MPPT_STEP_V refines the summit afterwards. 1 V over the 32 V range is
 *  33 points, and a P-V peak is several volts wide. */
#define MPPT_SWEEP_STEP_V       1.0f

/** Tracker periods held at each sweep point.
 *
 *  Derived, not chosen. The voltage loop settles in 20.8 ms at low
 *  irradiance against a tracker period of 10 ms, so sampling one period
 *  after the step would measure the transient and not the curve -- the
 *  mechanism case (d2) exposed. Four periods is 40 ms, 1.9x the settling
 *  time, and puts a full sweep at 33 x 40 ms = 1.32 s.
 *
 *  Low irradiance is the governing case and not a corner: partial shading
 *  happens at low sun elevation. Three periods would do for the HITL cases,
 *  where the peaks differ by 49 W and no plausible lag reorders them, but
 *  on the bench the curve is unknown and so is the separation. */
#define MPPT_SWEEP_DWELL        4u

/** Seconds between global sweeps.
 *
 *  Ten minutes. Periodic rather than triggered on a detected loss, because
 *  the only signal the firmware has is the array power, and a drop in power
 *  is what a cloud looks like too: there is no measurement that separates
 *  the wrong hill from less sun. A periodic policy is analysable and its
 *  cost is bounded by construction.
 *
 *  That cost is 1.32 s of sweeping in every 600, at an average of roughly
 *  40 per cent of available power given up while sweeping, which is about
 *  0.09 per cent of the harvest -- some 5 Wh over the seven-day window,
 *  against 239 Wh of declared model uncertainty. The interval is set by
 *  what the loss can be allowed to reach between sweeps, not by the cost of
 *  sweeping. */
/*  Overridable at compile time so a HITL run can exercise the trigger
 *  without simulating ten minutes: the stimuli last a few seconds, and the
 *  interval is a parameter rather than physics. The path under test is the
 *  real one -- counter, guards, request -- with only the clock shortened,
 *  which is the same reasoning the HITL rests on throughout. */
#ifndef SWEEP_INTERVAL_S
#define SWEEP_INTERVAL_S        600.0f
#endif

/* -------------------------------------------------------------------------
 * Protection
 * ---------------------------------------------------------------------- */

/** CC loop current limit [A]. */
#define I_LIMIT_A               14.0f

/** Hardware trip [A], comparator against an internal DAC. Cuts the PWM in
 *  under a microsecond without software in the path. */
#define I_TRIP_A                22.0f
#define I_TRIP_V                (I_TRIP_A * I_OUT_SHUNT_OHM * I_OUT_GAIN)

/** Dead time [s]. Starting point only: this is set on the bench against the
 *  gate waveform at test points 6 and 7, never by calculation. */
#define DEAD_TIME_S             100e-9f

/** Panel-absent detection. At night the body diode of Q1 holds VIN near 23 V,
 *  above the 18 V UVLO, so voltage alone cannot tell night from heavy cloud.
 *  Both conditions must hold, sustained. */
#define V_PV_ABSENT_V           30.0f
#define I_PV_ABSENT_A           0.1f
#define ABSENT_HOLD_S           5.0f

/** Fault retry policy. Repeated tripping at high cadence is the signature of
 *  broken hardware, and rearming into broken hardware destroys parts.
 *
 *  The converter latches off on the FAULT_MAX_RETRIES-th consecutive fault
 *  episode. An episode counts as consecutive unless the converter ran
 *  cleanly for FAULT_HEALTHY_S in between: resetting the budget on every
 *  rearm, as an earlier version did, meant a fault that recurred a moment
 *  after each restart was retried at about 1 Hz forever and never latched.
 *  Sixty seconds is a policy choice, not physics: long against the roughly
 *  one second cooldown-and-restart cycle, short against a flight. */
#define FAULT_COOLDOWN_S        0.5f
#define FAULT_MAX_RETRIES       5
#define FAULT_HEALTHY_S         60.0f

/* -------------------------------------------------------------------------
 * Thermal
 * ---------------------------------------------------------------------- */

/** NTC on the inductor. Current limit derates linearly between these, then
 *  faults.
 *
 *  Checked 20 August. The Wuerth high-current inductor family is rated to
 *  +125 C total, self-heating included, so the 110 C fault keeps 15 K of
 *  margin. Against the datasheet rise of 50 K at the 19.3 A rated current,
 *  scaled as current squared:
 *
 *    14.0 A at 40 C ambient -> 66 C, 24 K below the derate threshold
 *    19.3 A at 40 C ambient -> 90 C, exactly at it
 *
 *  So the ramp never engages inside the operating envelope, and starts
 *  precisely where rated current in the hottest plausible ambient would
 *  put the part.
 *
 *  What is NOT checked, and cannot be until the bench: the NTC sits on the
 *  inductor and derates the whole board. The MOSFETs and the LM5164 have
 *  their own junction limits and nothing measures them. These thresholds
 *  are a proxy resting on an unverified relationship between inductor
 *  surface temperature and semiconductor junction temperature. Confirm on
 *  the thermal envelope run before treating them as final. */
#define T_DERATE_START_C        90.0f
#define T_DERATE_END_C          110.0f
#define T_FAULT_C               110.0f

/** Temperature below which an overtemperature fault may rearm [degC].
 *
 *  Overtemperature waits for the inductor to cool rather than spending the
 *  retry budget. With a thermal time constant of the order of minutes (the
 *  HITL plant assumes two, unmeasured), a 0.5 s cooldown
 *  cannot shed a single kelvin, so an earlier version burned all five
 *  retries in about five seconds and latched the converter off for the rest
 *  of the flight on one hot afternoon. Resuming at the derate threshold
 *  gives 20 K of hysteresis and restarts at the full current limit, from
 *  which the derating ramp takes over again if the heat returns. */
#define T_RESUME_C              T_DERATE_START_C

/** NTC readings outside this band mean the sensor is broken, not that the
 *  inductor is at that temperature. A short reads as 630 degC and a broken
 *  trace as -95 degC, so faulting on the raw value would let a cold joint
 *  latch the converter off while an open trace disabled the protection in
 *  silence. Both are plausible on a part glued to an inductor that vibrates.
 *
 *  Outside the band the limit stays at nominal and a flag is raised, rather
 *  than derating. At 14 A the inductor rises 26 K, so even a sealed fuselage
 *  in the sun at 60 degC ambient leaves 29 K of margin to the 125 degC
 *  datasheet limit: the design does not overheat at its rated current, and
 *  the sensor guards against abnormal conditions rather than normal ones.
 *  Derating on a sensor failure would spend real energy protecting against
 *  something that cannot happen. */
#define T_SENSOR_MIN_C          -40.0f
#define T_SENSOR_MAX_C          150.0f

#endif /* PARAMS_H */
