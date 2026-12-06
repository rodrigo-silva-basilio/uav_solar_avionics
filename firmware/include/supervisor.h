/**
 * @file supervisor.h
 * @brief State machine, fault policy, thermal derating, panel detection.
 *
 * Runs in the main loop at SUPERVISOR_HZ. It decides whether the converter
 * switches and what current limit the control law gets. It never touches the
 * duty.
 *
 * Intervals are counted in calls, since hal_micros wraps every 71.6 min.
 * They stretch if the main loop falls behind, which none of them is
 * sensitive to.
 */
#ifndef SUPERVISOR_H
#define SUPERVISOR_H

#include <stdbool.h>
#include <stdint.h>

#include "hal.h"

/** Supervisor cadence [Hz]. */
#define SUPERVISOR_HZ 10.0f

typedef enum {
    SUP_STOP = 0,   /**< No usable panel, PWM off */
    SUP_PRECHARGE,  /**< Charging the bootstrap capacitor */
    SUP_RUNNING,    /**< Converting */
    SUP_FAULT,      /**< Tripped: cooling down, or latched off */
} supervisor_phase_t;

typedef struct {
    supervisor_phase_t phase;
    uint32_t ticks_in_phase;   /**< Calls since the phase was entered */
    uint32_t absent_ticks;     /**< Consecutive calls with no panel */
    uint32_t retries;          /**< Consecutive fault episodes, reset after
                                    FAULT_HEALTHY_S of clean running */
    bool     latched;          /**< Retries spent, needs a reset */
    bool     clear_request;    /**< Ask the HAL to clear the fault latch */
    bool     cleared;          /**< Latch already cleared this episode */
    bool     over_temp;        /**< This episode is an overtemperature */
    float    i_limit;          /**< Current limit for the control law [A] */
    bool     t_sensor_bad;     /**< NTC reading outside the plausible band */
} supervisor_state_t;

void supervisor_init(supervisor_state_t *s);

/**
 * @brief One supervisory step.
 *
 * @param s      State, updated in place.
 * @param m      Latest measurements.
 * @param fault  Hardware overcurrent trip asserted.
 * @param pgood  Auxiliary supply good.
 *
 * Does not call the HAL. main.c applies the result.
 */
void supervisor_step(supervisor_state_t *s, const hal_meas_t *m,
                     bool fault, bool pgood);

/** Whether the converter should be switching in the current phase. */
bool supervisor_wants_pwm(const supervisor_state_t *s);

/** Current limit after thermal derating [A], linear between
 *  T_DERATE_START_C and T_DERATE_END_C. */
float supervisor_derated_limit(float t_ind_c);

#endif /* SUPERVISOR_H */
