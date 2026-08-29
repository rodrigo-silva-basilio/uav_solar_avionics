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
    /* A requested sweep walks from the top of the range to the bottom,
     * samples every point, and hands the best one to perturb and observe.
     * It exists because P&O climbs the hill it starts on: HITL case (c)
     * settles on a 62.5 W peak at 51.0 V while a 186.9 W one sits at
     * 31.9 V, above the clamp, reachable, and never visited.
     *
     * The sweep is blind for its 1.32 s, so irradiance moving during it can
     * favour a point for the wrong reason. That is accepted and declared
     * rather than detected, because the only signal available for detecting
     * it is the power, which is what is moving. The bias is asymmetric and
     * benign: falling irradiance flatters the high-voltage points, which is
     * the hill the tracker would have been on regardless, and every swept
     * point is a legal reference, so a corrupted sweep degrades to the
     * behaviour without one. */
    if (s->sweep_pending && !s->sweeping) {
        s->sweep_pending = false;
        s->sweeping = true;
        s->v_ref = V_REF_MAX_V;
        s->best_v = V_REF_MAX_V;
        s->best_p = -1.0f;   /* so the first point wins even at zero power */
        s->dwell = MPPT_SWEEP_DWELL;
        return s->v_ref;
    }

    if (s->sweeping) {
        /* Sample only on the last period at each point. The earlier ones are
         * the voltage loop settling, and recording them would put the shape
         * of the curve at the mercy of the step response. Counting down to
         * one rather than to zero keeps the unsigned from wrapping should
         * MPPT_SWEEP_DWELL ever be set to zero. */
        if (s->dwell > 1u) {
            s->dwell--;
            return s->v_ref;
        }
        if (p_now > s->best_p) {
            s->best_p = p_now;
            s->best_v = s->v_ref;
        }
        /* Terminate on the value rather than on arithmetic done ahead of the
         * step, so the floor is always sampled whatever the step size. */
        if (s->v_ref <= V_REF_MIN_V) {
            /* mppt_init clears primed, so the first comparison after the
             * jump is not made against a power measured on another hill. */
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

    /* The first call has nothing to compare against. Recording power without
     * moving costs one period and avoids a step taken on no evidence. */
    if (!s->primed) {
        s->p_prev = p_now;
        s->primed = true;
        return s->v_ref;
    }

    /* Keep going while power improves, reverse when it does not. Equality
     * reverses too: on a flat curve the reference then dithers around the
     * maximum rather than drifting off it.
     *
     * Except where there is no power at all. Near the peak a tie means the
     * maximum is here; with the array delivering nothing it means the
     * comparison carries no information, and reversing on it makes the
     * reference alternate between two points instead of walking. That is a
     * trap at open circuit, where the lower duty limit holds d*V_pv at V_bus
     * and no current flows: the HITL held it for 5131 frames, and the frame
     * it escaped on moved from 6054 to 2727 for a 0.1 % change in
     * irradiance, which is rounding rather than physics. Keeping the
     * direction lets the walk downwards that mppt_init intends actually
     * happen. */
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
