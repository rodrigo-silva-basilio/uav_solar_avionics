/**
 * @file supervisor.h
 * @brief State machine, fault policy, thermal derating, panel detection.
 *
 * Runs in the main loop at SUPERVISOR_HZ, not in the control interrupt. It
 * decides whether the converter should be switching at all and what current
 * limit the control law is allowed; it never touches duty.
 *
 * Timing is counted in invocations rather than measured. Every interval here
 * tolerates tens of per cent of error, and counting calls avoids the wrap
 * that hal_micros suffers every 71.6 minutes, which a flight of any length
 * crosses repeatedly. The cost, stated plainly: these intervals stretch if
 * the main loop falls behind its cadence. Nothing here needs better.
 */
#ifndef SUPERVISOR_H
#define SUPERVISOR_H

#include <stdbool.h>
#include <stdint.h>

#include "hal.h"

/** Main loop cadence [Hz]. Sets the resolution of every interval below. */
#define SUPERVISOR_HZ 10.0f

typedef enum {
    SUP_STOP = 0,   /**< No panel worth running for; PWM off. */
    SUP_PRECHARGE,  /**< Charging the bootstrap capacitor. */
    SUP_RUNNING,    /**< Converting. */
    SUP_FAULT,      /**< Tripped; waiting out a cooldown or latched off. */
} supervisor_phase_t;

typedef struct {
    supervisor_phase_t phase;
    uint32_t ticks_in_phase;   /**< Invocations since the phase was entered */
    uint32_t absent_ticks;     /**< Consecutive invocations with no panel */
    uint32_t retries;          /**< Consecutive fault episodes; reset after
                                    FAULT_HEALTHY_S of clean running */
    bool     latched;          /**< Retry budget spent; reset required */
    bool     clear_request;    /**< Ask the HAL to clear the hardware latch */
    bool     cleared;          /**< Latch already cleared, this episode */
    bool     over_temp;        /**< This episode began as overtemperature */
    float    i_limit;          /**< Current limit for the control law [A] */
    bool     t_sensor_bad;     /**< Reading outside the plausibility band */
} supervisor_state_t;

void supervisor_init(supervisor_state_t *s);

/**
 * @brief One supervisory decision.
 *
 * @param s      State, updated in place.
 * @param m      Latest measurements.
 * @param fault  Whether the hardware trip is asserted.
 * @param pgood  Whether the auxiliary supply is good.
 *
 * Does not call the HAL. The caller applies the outcome, which keeps the
 * policy testable on the host without any hardware present and keeps the
 * order of PWM operations in one place rather than two.
 */
void supervisor_step(supervisor_state_t *s, const hal_meas_t *m,
                     bool fault, bool pgood);

/** Whether the converter should be switching in the current phase. */
bool supervisor_wants_pwm(const supervisor_state_t *s);

/**
 * @brief Current limit after thermal derating [A].
 *
 * Linear between T_DERATE_START_C and T_DERATE_END_C. Exposed separately so
 * a host test can sweep temperature without driving the state machine.
 */
float supervisor_derated_limit(float t_ind_c);

#endif /* SUPERVISOR_H */
