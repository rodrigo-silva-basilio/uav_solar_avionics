/**
 * @file mppt.c
 * @brief Perturb and observe.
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
    /* Downwards first. From open circuit that is the only useful direction,
     * and from anywhere else one wasted step costs ten milliseconds. */
    s->direction = -1.0f;
    s->primed = false;
}

float mppt_step(mppt_state_t *s, float p_now)
{
    /* The first call has nothing to compare against. Recording power without
     * moving costs one period and avoids a step taken on no evidence. */
    if (!s->primed) {
        s->p_prev = p_now;
        s->primed = true;
        return s->v_ref;
    }

    /* Keep going while power improves, reverse when it does not. Equality
     * reverses too: on a flat curve the reference then dithers around the
     * maximum rather than drifting off it. */
    if (p_now <= s->p_prev) {
        s->direction = -s->direction;
    }

    s->v_ref = clampf(s->v_ref + s->direction * MPPT_STEP_V,
                      V_REF_MIN_V, V_REF_MAX_V);
    s->p_prev = p_now;
    return s->v_ref;
}
