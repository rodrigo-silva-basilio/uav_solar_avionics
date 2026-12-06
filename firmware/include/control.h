/**
 * @file control.h
 * @brief Cascaded voltage and current loops with a minimum selector.
 *
 * The tracker sets a panel voltage reference, the CV loop holds it, and the
 * CC loop takes over when the current limit binds: whichever asks for less
 * duty wins. Compared with a tracker that perturbs the duty directly, this
 * costs an extra loop but lets the CV loop reject irradiance steps without
 * waiting for the tracker.
 *
 * Runs every CONTROL_PERIOD_S.
 */
#ifndef CONTROL_H
#define CONTROL_H

#include <stdbool.h>

#include "hal.h"

typedef struct {
    float integ_cv;      /**< CV integrator, in duty */
    float integ_cc;      /**< CC integrator, in duty */
    float notch_x1;      /**< Notch state, direct form II transposed */
    float notch_x2;
    float duty;          /**< Last applied duty, after all limits */
    float d_min;         /**< Lower duty limit used in the last step */
    bool  cc_active;     /**< Current loop won the selector */
} control_state_t;

/** Reset both loops to zero. Every cold start begins from the same state. */
void control_init(control_state_t *s);

/**
 * @brief One control cycle.
 *
 * @param s        Loop state, updated in place.
 * @param m        Measurements from one conversion.
 * @param v_pv_ref Panel voltage reference from the tracker [V].
 * @param i_limit  Current limit after thermal derating [A].
 * @return         Duty to apply, in [0, 1]. The caller writes it to the HAL.
 */
float control_step(control_state_t *s, const hal_meas_t *m,
                   float v_pv_ref, float i_limit);

/** Notch biquad coefficients. Public so the host test can check where the
 *  null lands. */
typedef struct {
    float b0, b1, b2, a1, a2;
} notch_coeffs_t;

notch_coeffs_t control_notch_coeffs(float f0_hz, float zeta_z, float zeta_p,
                                    float ts_s);

#endif /* CONTROL_H */
