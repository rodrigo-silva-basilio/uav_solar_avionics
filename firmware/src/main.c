/**
 * @file main.c
 * @brief Wires the control law, the tracker and the supervisor to a HAL.
 *
 * Identical in both build modes. Which HAL is linked decides whether this
 * drives a converter or a plant model, and nothing here knows which.
 *
 * Three cadences share one loop. Control runs every tick; the tracker acts
 * once per MPPT_TICKS ticks; the supervisor once per SUPERVISOR_TICKS. They
 * are derived from the periods in params.h rather than written as counts, so
 * changing a period cannot leave a stale divisor behind.
 *
 * Each cadence has its own down-counter rather than a modulus of one global
 * tick. A 32-bit tick at 10 kHz wraps after 119 hours, which a seven-day
 * mission crosses, and 2^32 is not a multiple of either divisor, so the wrap
 * would put one short interval into both schedules. The counters fire on
 * exactly the same frames as the modulus did until then.
 */
#include "control.h"
#include "hal.h"
#include "hitl_protocol.h"
#include "mppt.h"
#include "params.h"
#include "supervisor.h"

#define MPPT_TICKS       ((uint32_t)(MPPT_PERIOD_S / CONTROL_PERIOD_S + 0.5f))
#define SWEEP_INTERVAL_TICKS \
    ((uint32_t)(SWEEP_INTERVAL_S / CONTROL_PERIOD_S + 0.5f))
#define SUPERVISOR_TICKS ((uint32_t)(1.0f / (SUPERVISOR_HZ * CONTROL_PERIOD_S) \
                                     + 0.5f))

static uint16_t status_flags(const control_state_t *c,
                             const supervisor_state_t *s,
                             const mppt_state_t *t)
{
    uint16_t f = 0;
    if (mppt_sweeping(t))            { f |= HITL_FLAG_SWEEPING; }
    if (c->cc_active)                { f |= HITL_FLAG_CC_ACTIVE; }
    if (s->phase == SUP_FAULT)       { f |= HITL_FLAG_FAULT; }
    if (s->latched)                  { f |= HITL_FLAG_LATCHED; }
    if (s->clear_request)            { f |= HITL_FLAG_FAULT_CLEAR; }
    if (s->t_sensor_bad)             { f |= HITL_FLAG_T_SENSOR_BAD; }
    if (supervisor_wants_pwm(s))     { f |= HITL_FLAG_PWM_ON; }
    /* Whether the applied duty is sitting on a limit rather than where the
     * loop wanted it. Without this a trace of constant duty cannot be told
     * apart from a loop that is satisfied, and on a cold start the lower
     * limit binds for several hundred cycles before the loop has any
     * authority at all. */
    if (c->duty <= c->d_min + 1e-6f) { f |= HITL_FLAG_AT_D_MIN; }
    if (c->duty >= D_MAX - 1e-6f)    { f |= HITL_FLAG_AT_D_MAX; }
    return f;
}

int main(void)
{
    control_state_t control;
    mppt_state_t mppt;
    supervisor_state_t supervisor;
    hal_meas_t m;

    hal_init();

    control_init(&control);
    supervisor_init(&supervisor);
    /* Start the tracker at open circuit and walk down, which is where a cold
     * start begins with no current drawn. */
    mppt_init(&mppt, V_REF_MAX_V);

    uint32_t sup_countdown = SUPERVISOR_TICKS;
    uint32_t mppt_countdown = MPPT_TICKS;
    bool heartbeat = false;
    uint32_t since_sweep = 0;
    /* A HITL run may shorten the interval so a few-second stimulus reaches
     * the trigger at all. Zero, and every board build, leaves the
     * compiled-in value: only the clock is compressed, the counter and the
     * guards under test are the flight ones. */
    uint32_t sweep_ticks = SWEEP_INTERVAL_TICKS;
    if (hitl_sweep_interval_ticks != NULL
            && hitl_sweep_interval_ticks() > 0u) {
        sweep_ticks = hitl_sweep_interval_ticks();
    }
    float v_ref = V_REF_MAX_V;
    bool pwm_on = false;

    for (;;) {
        hal_wait_tick();
        hal_read_all(&m);

        const bool sup_due = (--sup_countdown == 0u);
        if (sup_due) {
            sup_countdown = SUPERVISOR_TICKS;
        }
        const bool mppt_due = (--mppt_countdown == 0u);
        if (mppt_due) {
            mppt_countdown = MPPT_TICKS;
        }

        if (sup_due) {
            supervisor_step(&supervisor, &m,
                            hal_fault_active(), hal_pgood());
            if (supervisor.clear_request) {
                hal_fault_clear();
            }

            const bool want = supervisor_wants_pwm(&supervisor);
            if (want && !pwm_on) {
                /* Charge the bootstrap capacitor before the high side is
                 * asked to switch, and restart the loops from rest: their
                 * accumulated state describes an operating point that no
                 * longer exists. */
                hal_precharge_bootstrap();
                control_init(&control);
                /* Seed the tracker from the panel rather than from a
                 * constant. With the stage open no current flows, so m.v_pv
                 * is the true open-circuit voltage, which V_REF_MAX_V is
                 * not: Voc runs from 52 V at 60 degC to 64 V at -20, and the
                 * constant is only reachable at the cold end. Seeded above
                 * Voc the loop drives the duty to its lower limit, where
                 * d*V_pv equals V_bus and no current flows, so the array
                 * delivers nothing and P&O has no gradient to follow. That
                 * is a stable equilibrium at zero output, and the HITL held
                 * it for three simulated seconds at 25 degC.
                 *
                 * One step below open circuit rather than at it. At Voc the
                 * power is zero on both sides of a perturbation, and
                 * mppt_step reverses on a tie, so the reference would dither
                 * across Voc without ever walking down. One step below, the
                 * array already delivers tens of watts and the comparison
                 * carries information. */
                mppt_init(&mppt, m.v_pv - MPPT_STEP_V);
                v_ref = mppt.v_ref;
                hal_pwm_enable();
            } else if (!want && pwm_on) {
                hal_pwm_disable();
            }
            pwm_on = want;

            heartbeat = !heartbeat;
            hal_led_heartbeat(heartbeat);
            hal_led_fault(supervisor.phase == SUP_FAULT);
        }

        /* Ask for a global sweep on a timer. Perturb and observe climbs
         * the hill it starts on, and a conducting bypass diode puts a
         * taller one elsewhere on the curve: HITL case (c) gives up 66.6
         * per cent on shade_20_3x28 without this.
         *
         * The counter is its own rather than a modulus of tick, so that a
         * restart resets it: after a fault the tracker is reseeded from
         * open circuit and a sweep immediately afterwards would measure a
         * curve the loop has not settled onto.
         *
         * Two conditions guard it, and both are things the tracker cannot
         * see for itself. The stage has to be switching, or a sweep would
         * walk a reference nothing is following. And the array has to be
         * delivering, or every point reads the same zero and the sweep
         * would hand back its starting point having learnt nothing --
         * P_ZERO_W is the same threshold mppt_step uses to decide a
         * comparison carries information.
         *
         * There is deliberately no check on the current loop having
         * authority. control.cc_active reports which loop won the last
         * cycle, but a single cycle says nothing about the ten minutes to
         * the next sweep, and a sweep refused because the limit bound at the
         * instant of the request would simply be deferred a full interval.
         * The cost of sweeping while the current limit binds is one wasted
         * sweep, which the next one corrects. */
        if (pwm_on && ++since_sweep >= sweep_ticks) {
            since_sweep = 0;
            if (m.v_pv * m.i_pv > P_ZERO_W) {
                mppt_request_sweep(&mppt);
            }
        }
        if (!pwm_on) {
            since_sweep = 0;
        }

        if (pwm_on && mppt_due) {
            v_ref = mppt_step(&mppt, m.v_pv * m.i_pv);
        }

        const float duty = control_step(&control, &m, v_ref,
                                        supervisor.i_limit);

        if (hitl_set_status) {
            hitl_set_status((uint8_t)supervisor.phase,
                            status_flags(&control, &supervisor, &mppt), 0,
                            v_ref, supervisor.i_limit);
        }
        hal_write_duty(duty);
    }
}
