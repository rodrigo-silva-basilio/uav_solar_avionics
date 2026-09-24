/**
 * @file supervisor.c
 * @brief State machine, fault policy, thermal derating, panel detection.
 */
#include "supervisor.h"

#include "params.h"

/* Intervals as invocation counts. Rounded up so a threshold is never reached
 * early; a fifth of a second either way means nothing to any of these. */
#define TICKS(seconds) ((uint32_t)((seconds) * SUPERVISOR_HZ + 0.999f))

#define ABSENT_TICKS    TICKS(ABSENT_HOLD_S)
#define COOLDOWN_TICKS  TICKS(FAULT_COOLDOWN_S)
#define HEALTHY_TICKS   TICKS(FAULT_HEALTHY_S)

/* Long enough to charge the bootstrap capacitor several thousand times over.
 * The time constant is tens of nanoseconds, so this is not a delicate number;
 * it exists because omitting the phase entirely is the plausible mistake. */
#define PRECHARGE_TICKS 1u

static void enter(supervisor_state_t *s, supervisor_phase_t phase)
{
    s->phase = phase;
    s->ticks_in_phase = 0;
}

float supervisor_derated_limit(float t_ind_c)
{
    if (t_ind_c <= T_DERATE_START_C) {
        return I_LIMIT_A;
    }
    if (t_ind_c >= T_DERATE_END_C) {
        return 0.0f;
    }
    const float span = T_DERATE_END_C - T_DERATE_START_C;
    return I_LIMIT_A * (T_DERATE_END_C - t_ind_c) / span;
}

/* At night the body diode of Q1 holds VIN near 23 V, above the 18 V UVLO, so
 * voltage alone cannot separate darkness from heavy cloud. Both conditions
 * have to hold, and hold for a while: a passing cloud is not nightfall. */
static bool panel_absent(const hal_meas_t *m)
{
    return m->v_pv < V_PV_ABSENT_V && m->i_pv < I_PV_ABSENT_A;
}

void supervisor_init(supervisor_state_t *s)
{
    s->phase = SUP_STOP;
    s->ticks_in_phase = 0;
    s->absent_ticks = ABSENT_TICKS;   /* start assuming no panel until seen */
    s->retries = 0;
    s->latched = false;
    s->clear_request = false;
    s->cleared = false;
    s->over_temp = false;
    s->i_limit = I_LIMIT_A;
    s->t_sensor_bad = false;
}

bool supervisor_wants_pwm(const supervisor_state_t *s)
{
    return s->phase == SUP_PRECHARGE || s->phase == SUP_RUNNING;
}

void supervisor_step(supervisor_state_t *s, const hal_meas_t *m,
                     bool fault, bool pgood)
{
    s->ticks_in_phase++;
    s->clear_request = false;   /* one-shot */

    /* Saturating: at 10 Hz a free-running count would wrap after 13 years
     * of darkness and read, for one tick, as a panel present. */
    if (!panel_absent(m)) {
        s->absent_ticks = 0;
    } else if (s->absent_ticks < UINT32_MAX) {
        s->absent_ticks++;
    }
    /* A broken sensor is not a hot inductor. See T_SENSOR_MIN_C. */
    s->t_sensor_bad = !(m->t_ind > T_SENSOR_MIN_C && m->t_ind < T_SENSOR_MAX_C);
    s->i_limit = s->t_sensor_bad ? I_LIMIT_A
                                 : supervisor_derated_limit(m->t_ind);

    /* Overtemperature is a fault in its own right, not merely a derate to
     * zero: at zero limit the loop would sit there indefinitely with the
     * stage still switching. */
    const bool too_hot = !s->t_sensor_bad && m->t_ind >= T_FAULT_C;
    if ((fault || too_hot) && s->phase != SUP_FAULT) {
        enter(s, SUP_FAULT);
        s->cleared = false;
        s->over_temp = too_hot;
        return;
    }

    switch (s->phase) {
    case SUP_STOP:
        if (!s->latched && pgood && s->absent_ticks == 0) {
            enter(s, SUP_PRECHARGE);
        }
        break;

    case SUP_PRECHARGE:
        if (s->ticks_in_phase >= PRECHARGE_TICKS) {
            enter(s, SUP_RUNNING);
        }
        break;

    case SUP_RUNNING:
        /* The retry budget is per episode, not per lifetime: a trip this
         * morning should not narrow the margin this afternoon. But reaching
         * RUNNING is not evidence of health, since a fault that returns a
         * moment after every restart does exactly that. Only a stretch of
         * clean running clears the count. */
        if (s->ticks_in_phase >= HEALTHY_TICKS) {
            s->retries = 0;
        }
        if (s->absent_ticks >= ABSENT_TICKS) {
            enter(s, SUP_STOP);
        }
        break;

    case SUP_FAULT:
        if (s->latched || s->ticks_in_phase < COOLDOWN_TICKS) {
            break;
        }
        /* Overtemperature is waited out, not retried. The inductor cannot
         * shed a kelvin in one cooldown, so retrying would spend the whole
         * budget in seconds and latch the converter off for the flight.
         * A sensor that has failed in the meantime is ignored, as it is
         * everywhere else in this module. */
        if (too_hot) {
            s->over_temp = true;
        }
        if (s->over_temp) {
            if (!s->t_sensor_bad && m->t_ind > T_RESUME_C) {
                break;
            }
            s->over_temp = false;
            if (!fault) {
                enter(s, SUP_STOP);
                break;
            }
            /* A hardware trip is latched as well: handle it below. */
        }
        /* The HRTIM fault input latches, so `fault` stays asserted after
         * the cooldown whether or not the condition is gone. Clear it and
         * judge on the next tick: without this every fault, however
         * transient, spends the whole retry budget and ends latched. */
        if (!s->cleared) {
            s->clear_request = true;
            s->cleared = true;
            break;
        }

        if (fault || too_hot) {
            /* Still asserted after the cooldown, so rearming would only trip
             * again. Spend a retry and wait again. */
            s->ticks_in_phase = 0;
            s->cleared = false;
            if (++s->retries >= FAULT_MAX_RETRIES) {
                s->latched = true;
            }
            break;
        }
        if (++s->retries >= FAULT_MAX_RETRIES) {
            /* Repeated tripping at high cadence is what broken hardware looks
             * like, and rearming into broken hardware destroys parts. A
             * stopped converter is preferable to one that keeps trying. */
            s->latched = true;
            break;
        }
        enter(s, SUP_STOP);
        break;
    }
}
