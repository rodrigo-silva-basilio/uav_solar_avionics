/**
 * @file control.h
 * @brief Cascaded voltage and current loops with a minimum selector.
 *
 * The tracker sets a panel voltage reference; the CV loop holds it; the CC
 * loop overrides when the current limit binds. Whichever asks for less duty
 * wins. This differs from the common arrangement where the tracker perturbs
 * duty directly: it costs an inner loop and buys a fast path for irradiance
 * disturbances, which are then rejected by the CV loop rather than waited
 * out by the tracker.
 *
 * Runs every CONTROL_PERIOD_S, driven by hal_wait_tick.
 */
#ifndef CONTROL_H
#define CONTROL_H

#include <stdbool.h>

#include "hal.h"

/** Loop state. Owned by the caller so it can be inspected and logged. */
typedef struct {
    float integ_cv;      /**< CV integrator, in duty */
    float integ_cc;      /**< CC integrator, in duty */
    float notch_x1;      /**< Notch delay line, direct form II transposed */
    float notch_x2;
    float duty;          /**< Last applied duty, after all limits */
    float d_min;         /**< Live lower limit, for logging */
    bool  cc_active;     /**< Whether the current loop won the selector */
} control_state_t;

/**
 * @brief Reset the loops to a cold start.
 *
 * Integrators to zero, not to some estimate of the operating point. The cold
 * start is a tested case rather than an edge case, so it starts from the same
 * place every time.
 */
void control_init(control_state_t *s);

/**
 * @brief One control cycle: measurements and a reference in, duty out.
 *
 * @param s        Loop state, updated in place.
 * @param m        Measurements from one conversion.
 * @param v_pv_ref Panel voltage reference from the tracker [V].
 * @param i_limit  Current limit [A], derated by the supervisor when hot.
 * @return         Duty applied, in [0, 1].
 *
 * The caller writes this to the HAL; the function does not, so it stays
 * testable without a HAL present.
 */
float control_step(control_state_t *s, const hal_meas_t *m,
                   float v_pv_ref, float i_limit);

/**
 * @brief Notch coefficients, computed once at startup.
 *
 * Exposed only so a host test can sweep the discrete filter and confirm the
 * null lands where it should. Bilinear discretisation without frequency
 * prewarping moves it by about 4 per cent, which sounds harmless until you
 * note the notch is only around 21 Hz wide: it would miss entirely, cost
 * cycles every period, and attenuate nothing.
 */
typedef struct {
    float b0, b1, b2, a1, a2;
} notch_coeffs_t;

notch_coeffs_t control_notch_coeffs(float f0_hz, float zeta_z, float zeta_p,
                                    float ts_s);

#endif /* CONTROL_H */
