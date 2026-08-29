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

    /* Global sweep. Perturb and observe climbs the hill it starts on, and
     * with a bypass diode conducting the P-V curve has more than one. */
    bool     sweeping;      /**< A sweep is running */
    bool     sweep_pending; /**< A sweep is requested for the next step */
    unsigned dwell;         /**< Tracker periods left at the present point */
    float    best_v;        /**< Best reference seen so far this sweep [V] */
    float    best_p;        /**< Array power there [W] */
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

/**
 * @brief Ask for a global sweep at the next perturbation.
 *
 * The caller owns the policy, because the tracker cannot see the conditions
 * that make a sweep pointless or misleading: darkness, and the current loop
 * holding the panel off its commanded reference. A request made while a
 * sweep is running is dropped rather than queued; a periodic caller simply
 * asks again next period.
 */
void mppt_request_sweep(mppt_state_t *s);

/**
 * @brief Whether a sweep is in progress.
 *
 * For logging. The harvest given up during a sweep belongs inside the
 * tracking efficiency, not excluded from it -- an efficiency that ignores
 * the cost of its own mitigation is not the efficiency of the system.
 */
bool mppt_sweeping(const mppt_state_t *s);

#endif /* MPPT_H */
