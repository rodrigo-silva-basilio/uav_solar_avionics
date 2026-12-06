/**
 * @file supervisor.c
 * @brief State machine, fault policy, thermal derating, panel detection.
 */
#include "supervisor.h"

#include "params.h"

/* Intervals as invocation counts, rounded up so a threshold is never reached
 * early. */
#define TICKS(seconds) ((uint32_t)((seconds) * SUPERVISOR_HZ + 0.999f))

#define ABSENT_TICKS    TICKS(ABSENT_HOLD_S)
#define COOLDOWN_TICKS  TICKS(FAULT_COOLDOWN_S)
#define HEALTHY_TICKS   TICKS(FAULT_HEALTHY_S)

/* The bootstrap time constant is tens of nanoseconds. One tick is plenty. */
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

/* At night the body diode of Q1 holds VIN near 23 V, above the UVLO.
 * Voltage alone cannot tell darkness from heavy cloud. */
static bool panel_absent(const hal_meas_t *m)
{
    return m->v_pv < V_PV_ABSENT_V && m->i_pv < I_PV_ABSENT_A;
}

void supervisor_init(supervisor_state_t *s)
{
    s->phase = SUP_STOP;
    s->ticks_in_phase = 0;
    s->absent_ticks = ABSENT_TICKS;   /* assume no panel until one is seen */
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

    if (!panel_absent(m)) {
        s->absent_ticks = 0;
    } else if (s->absent_ticks < UINT32_MAX) {
        s->absent_ticks++;
    }

    /* An out-of-band reading means a broken sensor. Keep the nominal limit
     * and flag it (see T_SENSOR_MIN_C). */
    s->t_sensor_bad = !(m->t_ind > T_SENSOR_MIN_C && m->t_ind < T_SENSOR_MAX_C);
    s->i_limit = s->t_sensor_bad ? I_LIMIT_A
                                 : supervisor_derated_limit(m->t_ind);

    /* Overtemperature is handled as a fault so that the stage stops
     * switching. */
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
        /* Only a stretch of clean running resets the retry count. Resetting
         * on every restart would let a fault that recurs just after each
         * restart retry forever. */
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
        /* Overtemperature is waited out down to T_RESUME_C without spending
         * retries: a 0.5 s cooldown cannot shed a kelvin, and retrying would
         * latch the converter off within seconds. */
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
            /* A hardware trip is pending as well, handled below. */
        }
        /* The HRTIM fault flag latches. Clear it and look again on the next
         * tick before deciding the fault is still there. */
        if (!s->cleared) {
            s->clear_request = true;
            s->cleared = true;
            break;
        }

        if (fault || too_hot) {
            s->ticks_in_phase = 0;
            s->cleared = false;
            if (++s->retries >= FAULT_MAX_RETRIES) {
                s->latched = true;
            }
            break;
        }
        if (++s->retries >= FAULT_MAX_RETRIES) {
            s->latched = true;
            break;
        }
        enter(s, SUP_STOP);
        break;
    }
}
