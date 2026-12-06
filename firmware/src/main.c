/**
 * @file main.c
 * @brief Main loop: control every tick, MPPT and supervisor at lower rates.
 *
 * The same file builds for the board and for the HITL. Only the HAL differs.
 *
 * Each rate has its own down-counter instead of a modulus of a global tick.
 * A 32-bit tick at 10 kHz wraps after 119 h, which a seven-day flight
 * crosses, and the wrap would put one short interval into both schedules.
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
    mppt_init(&mppt, V_REF_MAX_V);

    uint32_t sup_countdown = SUPERVISOR_TICKS;
    uint32_t mppt_countdown = MPPT_TICKS;
    bool heartbeat = false;
    uint32_t since_sweep = 0;
    /* The HITL can shorten the sweep interval so a few-second stimulus
     * reaches it. Board builds always use the compiled-in value. */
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
                hal_precharge_bootstrap();
                control_init(&control);
                /* With the stage off no current flows and v_pv is the actual
                 * Voc (52 to 64 V over temperature). Seeding at V_REF_MAX_V
                 * instead would put the reference above Voc on warm days,
                 * where the duty sits at d_min, no power flows and P&O has
                 * no gradient. One step below Voc the array already gives
                 * tens of watts. */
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

        /* Periodic global sweep, only while switching and while the array
         * is producing (below P_ZERO_W every point reads zero). The counter
         * restarts with the stage so a sweep never runs straight after a
         * restart. No check on the current loop: a sweep while it binds is
         * wasted, and the next one corrects it. */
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
