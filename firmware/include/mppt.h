/**
 * @file mppt.h
 * @brief Perturb and observe, producing a panel voltage reference.
 *
 * The tracker moves a panel voltage reference, and the inner voltage loop
 * rejects irradiance changes on its own, much faster than the 10 ms tracker
 * period.
 *
 * Runs every MPPT_PERIOD_S, i.e. once every hundred control cycles.
 */
#ifndef MPPT_H
#define MPPT_H

#include <stdbool.h>

typedef struct {
    float v_ref;      /**< Panel voltage reference [V] */
    float p_prev;     /**< Array power at the previous step [W] */
    float direction;  /**< +1 or -1 */
    bool  primed;     /**< p_prev holds a real measurement */

    /* Global sweep, for P-V curves with more than one peak. */
    bool     sweeping;      /**< A sweep is running */
    bool     sweep_pending; /**< Start a sweep on the next step */
    unsigned dwell;         /**< Tracker periods left at this point */
    float    best_v;        /**< Best reference so far in this sweep [V] */
    float    best_p;        /**< Array power there [W] */
} mppt_state_t;

/** Start the tracker at a given panel voltage. The first mppt_step call only
 *  records power. */
void mppt_init(mppt_state_t *s, float v_start);

/** One perturbation. Takes the array power, returns the new reference [V]. */
float mppt_step(mppt_state_t *s, float p_now);

/**
 * @brief Request a global sweep at the next step.
 *
 * The caller decides when, since only it knows whether the stage is running
 * and the array is producing. A request during a sweep is dropped.
 */
void mppt_request_sweep(mppt_state_t *s);

/** Whether a sweep is in progress (logging only). */
bool mppt_sweeping(const mppt_state_t *s);

#endif /* MPPT_H */
