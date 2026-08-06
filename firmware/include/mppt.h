/**
 * @file mppt.h
 * @brief Perturb and observe, producing a panel voltage reference.
 *
 * The tracker moves a voltage reference rather than the duty cycle directly.
 * The inner voltage loop then rejects irradiance disturbances on its own
 * timescale instead of the tracker having to walk them out, which matters
 * because the hard case is a cloud edge at five per cent per ten
 * milliseconds and the tracker itself only acts every ten.
 *
 * Runs every MPPT_PERIOD_S, that is once per hundred control cycles.
 */
#ifndef MPPT_H
#define MPPT_H

#include <stdbool.h>

typedef struct {
    float v_ref;      /**< Panel voltage reference [V] */
    float p_prev;     /**< Array power at the previous perturbation [W] */
    float direction;  /**< +1 or -1, the sense of the last step */
    bool  primed;     /**< Whether p_prev holds a real measurement yet */
} mppt_state_t;

/**
 * @brief Start the tracker at a given panel voltage.
 *
 * The first perturbation carries no information, since there is nothing to
 * compare against, so the first call to mppt_step only records power.
 */
void mppt_init(mppt_state_t *s, float v_start);

/**
 * @brief One perturbation. Returns the new reference [V].
 *
 * Power is passed in rather than computed here so the caller decides which
 * measurements it came from, and so the tracker stays testable against a
 * synthetic curve with no measurement structure involved.
 */
float mppt_step(mppt_state_t *s, float p_now);

#endif /* MPPT_H */
