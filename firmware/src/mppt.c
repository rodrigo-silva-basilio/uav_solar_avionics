/**
 * @file mppt.c
 * @brief Perturb and observe, with a periodic global sweep.
 */
#include "mppt.h"

#include "params.h"

static float clampf(float x, float lo, float hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

void mppt_init(mppt_state_t *s, float v_start)
{
    s->v_ref = clampf(v_start, V_REF_MIN_V, V_REF_MAX_V);
    s->p_prev = 0.0f;
    /* Start downwards: from open circuit it is the only useful direction. */
    s->direction = -1.0f;
    s->primed = false;

    s->sweeping = false;
    s->sweep_pending = false;
    s->dwell = 0u;
    s->best_v = s->v_ref;
    s->best_p = 0.0f;
}

void mppt_request_sweep(mppt_state_t *s)
{
    s->sweep_pending = true;
}

bool mppt_sweeping(const mppt_state_t *s)
{
    return s->sweeping;
}

float mppt_step(mppt_state_t *s, float p_now)
{
    /* Global sweep: walk the reference from V_REF_MAX_V down to V_REF_MIN_V,
     * keep the best point, and restart P&O there. Needed under partial
     * shading, where P&O stays on the hill it starts on (HITL case (c):
     * 62.5 W at 51.0 V while a 186.9 W peak sits at 31.9 V).
     *
     * Irradiance changing during the 1.33 s sweep can bias the choice. This
     * is accepted because every swept point is a valid reference, and a bad
     * sweep is no worse than not sweeping. */
    if (s->sweep_pending && !s->sweeping) {
        s->sweep_pending = false;
        s->sweeping = true;
        s->v_ref = V_REF_MAX_V;
        s->best_v = V_REF_MAX_V;
        s->best_p = -1.0f;   /* first point wins even at zero power */
        s->dwell = MPPT_SWEEP_DWELL;
        return s->v_ref;
    }

    if (s->sweeping) {
        /* Sample only on the last period at each point. The earlier ones
         * are the voltage loop settling. Counting down to one keeps the
         * counter from wrapping if MPPT_SWEEP_DWELL is ever zero. */
        if (s->dwell > 1u) {
            s->dwell--;
            return s->v_ref;
        }
        if (p_now > s->best_p) {
            s->best_p = p_now;
            s->best_v = s->v_ref;
        }
        if (s->v_ref <= V_REF_MIN_V) {
            /* mppt_init clears primed. The first P&O comparison is then not
             * made against a power measured on another hill. */
            float best = s->best_v;
            s->sweeping = false;
            mppt_init(s, best);
            return s->v_ref;
        }
        s->v_ref = clampf(s->v_ref - MPPT_SWEEP_STEP_V,
                          V_REF_MIN_V, V_REF_MAX_V);
        s->dwell = MPPT_SWEEP_DWELL;
        return s->v_ref;
    }

    /* Nothing to compare against on the first call. */
    if (!s->primed) {
        s->p_prev = p_now;
        s->primed = true;
        return s->v_ref;
    }

    /* Keep going while power rises, reverse otherwise. A tie also reverses,
     * which makes the reference dither around a flat maximum.
     *
     * The exception is when neither reading is above P_ZERO_W. At open
     * circuit both powers are zero, and reversing on that tie makes the
     * reference oscillate between two points instead of walking down. */
    if (p_now > P_ZERO_W || s->p_prev > P_ZERO_W) {
        if (p_now <= s->p_prev) {
            s->direction = -s->direction;
        }
    }

    s->v_ref = clampf(s->v_ref + s->direction * MPPT_STEP_V,
                      V_REF_MIN_V, V_REF_MAX_V);
    s->p_prev = p_now;
    return s->v_ref;
}
