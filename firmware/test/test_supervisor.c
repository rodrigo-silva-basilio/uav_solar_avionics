/**
 * @file test_supervisor.c
 * @brief Host tests for the supervisory state machine.
 *
 * The whole module is testable here, which is why it takes no HAL calls and
 * measures no time. Intervals are invocation counts, so a five second hold
 * is fifty calls rather than a five second wait, and a test suite that has to
 * sleep is a test suite nobody runs.
 *
 *     cc -std=c11 -Iinclude test/test_supervisor.c src/supervisor.c -o /tmp/t
 */
#include <math.h>
#include <stdio.h>

#include "params.h"
#include "supervisor.h"

static int failures;

static void check(int condition, const char *what)
{
    printf("  %-58s %s\n", what, condition ? "ok" : "FAIL");
    failures += !condition;
}

static hal_meas_t sunlit(void)
{
    hal_meas_t m = { .v_pv = 48.0f, .i_pv = 5.85f,
                     .v_bus = 24.0f, .i_out = 6.1f, .t_ind = 40.0f };
    return m;
}

static hal_meas_t dark(void)
{
    hal_meas_t m = { .v_pv = 23.0f, .i_pv = 0.0f,
                     .v_bus = 24.0f, .i_out = 0.0f, .t_ind = 20.0f };
    return m;
}

static void run(supervisor_state_t *s, const hal_meas_t *m,
                bool fault, bool pgood, int n)
{
    for (int i = 0; i < n; i++) {
        supervisor_step(s, m, fault, pgood);
    }
}

static void test_starts_stopped_and_needs_a_panel(void)
{
    supervisor_state_t s;
    hal_meas_t night = dark();
    hal_meas_t day = sunlit();

    printf("startup\n");
    supervisor_init(&s);
    check(s.phase == SUP_STOP, "begins stopped rather than assuming a panel");
    check(!supervisor_wants_pwm(&s), "and with the stage off");

    run(&s, &night, false, true, 20);
    check(s.phase == SUP_STOP, "stays stopped in darkness");

    run(&s, &day, false, true, 5);
    check(s.phase == SUP_RUNNING, "starts once the panel appears");
    check(supervisor_wants_pwm(&s), "and enables the stage");
}

/* The auxiliary rail has to be up before the gate drivers are asked to do
 * anything, so PGOOD gates the start rather than merely being reported. */
static void test_waits_for_the_auxiliary_supply(void)
{
    supervisor_state_t s;
    hal_meas_t day = sunlit();

    printf("auxiliary supply\n");
    supervisor_init(&s);
    run(&s, &day, false, false, 50);
    check(s.phase == SUP_STOP, "will not start without PGOOD");

    run(&s, &day, false, true, 5);
    check(s.phase == SUP_RUNNING, "starts when PGOOD asserts");
}

/* At night the body diode of Q1 holds VIN near 23 V, above the 18 V UVLO, so
 * low voltage alone would also fire on heavy cloud. Both conditions must hold
 * and must persist. */
static void test_panel_detection_needs_both_conditions(void)
{
    supervisor_state_t s;
    hal_meas_t day = sunlit();
    hal_meas_t night = dark();

    printf("panel detection\n");
    supervisor_init(&s);
    run(&s, &day, false, true, 5);

    hal_meas_t low_volts_but_current = night;
    low_volts_but_current.i_pv = 2.0f;
    run(&s, &low_volts_but_current, false, true, 200);
    check(s.phase == SUP_RUNNING, "low voltage with current is not darkness");

    hal_meas_t no_current_but_volts = night;
    no_current_but_volts.v_pv = 55.0f;
    run(&s, &no_current_but_volts, false, true, 200);
    check(s.phase == SUP_RUNNING, "no current at open circuit is not darkness");

    run(&s, &night, false, true, (int)(ABSENT_HOLD_S * SUPERVISOR_HZ) - 2);
    check(s.phase == SUP_RUNNING, "does not stop before the hold expires");

    run(&s, &night, false, true, 4);
    check(s.phase == SUP_STOP, "stops once darkness persists");
}

static void test_fault_recovers_then_latches(void)
{
    supervisor_state_t s;
    hal_meas_t day = sunlit();
    const int cooldown = (int)(FAULT_COOLDOWN_S * SUPERVISOR_HZ) + 2;

    printf("fault policy\n");
    supervisor_init(&s);
    run(&s, &day, false, true, 5);

    run(&s, &day, true, true, 1);
    check(s.phase == SUP_FAULT, "trips on the hardware fault");
    check(!supervisor_wants_pwm(&s), "and disables the stage");

    run(&s, &day, false, true, cooldown);
    run(&s, &day, false, true, 5);
    check(s.phase == SUP_RUNNING, "rearms after the cooldown once clear");

    /* A fault that will not clear is what broken hardware looks like.
     * Rearming into it forever destroys parts, so the budget is finite. */
    supervisor_init(&s);
    run(&s, &day, false, true, 5);
    run(&s, &day, true, true, cooldown * (FAULT_MAX_RETRIES + 2));
    check(s.latched, "latches off after the retry budget is spent");
    check(!supervisor_wants_pwm(&s), "and stays off");

    run(&s, &day, false, true, 500);
    check(s.phase != SUP_RUNNING, "does not restart on its own once latched");
}

/* A trip in the morning should not narrow the margin in the afternoon, so the
 * budget is per episode rather than per lifetime. */
static void test_retry_budget_resets_after_a_clean_run(void)
{
    supervisor_state_t s;
    hal_meas_t day = sunlit();
    const int cooldown = (int)(FAULT_COOLDOWN_S * SUPERVISOR_HZ) + 2;
    const int healthy = (int)(FAULT_HEALTHY_S * SUPERVISOR_HZ) + 1;

    printf("retry budget\n");
    supervisor_init(&s);
    run(&s, &day, false, true, 5);

    for (int episode = 0; episode < FAULT_MAX_RETRIES + 3; episode++) {
        run(&s, &day, true, true, 1);
        run(&s, &day, false, true, cooldown + 5 + healthy);
    }
    check(!s.latched, "isolated trips over time do not exhaust the budget");
    check(s.phase == SUP_RUNNING, "and the converter keeps running");
}

/* The signature of broken hardware: the fault clears during the cooldown,
 * the converter restarts, and it trips again straight away. Each restart
 * reaches RUNNING, which an earlier version took as proof of health and so
 * retried forever at about one hertz. */
static void test_fault_recurring_after_each_restart_latches(void)
{
    supervisor_state_t s;
    hal_meas_t day = sunlit();

    printf("recurring fault\n");
    supervisor_init(&s);
    run(&s, &day, false, true, 5);

    int restarts = 0;
    for (int i = 0; i < 2000 && !s.latched; i++) {
        const bool trip = (s.phase == SUP_RUNNING);
        restarts += trip;
        supervisor_step(&s, &day, trip, true);
    }
    check(s.latched, "a fault that returns on every restart latches");
    check(restarts == FAULT_MAX_RETRIES,
          "after exactly FAULT_MAX_RETRIES episodes");
    check(!supervisor_wants_pwm(&s), "and leaves the stage off");
}

/* Overtemperature is waited out. The inductor cools over minutes, so a
 * policy that retried on the fault cooldown would latch within seconds. */
static void test_overtemperature_waits_to_cool(void)
{
    supervisor_state_t s;
    hal_meas_t day = sunlit();
    hal_meas_t hot = day;
    hal_meas_t warm = day;
    hal_meas_t cool = day;
    hot.t_ind = T_FAULT_C + 5.0f;
    warm.t_ind = 0.5f * (T_RESUME_C + T_FAULT_C);
    cool.t_ind = T_RESUME_C - 5.0f;

    printf("overtemperature recovery\n");
    supervisor_init(&s);
    run(&s, &day, false, true, 5);

    run(&s, &hot, false, true, 1);
    check(s.phase == SUP_FAULT, "trips on overtemperature");

    /* Five minutes hot, then five warm: far longer than the whole retry
     * budget on the fault cooldown. */
    run(&s, &hot, false, true, (int)(300.0f * SUPERVISOR_HZ));
    run(&s, &warm, false, true, (int)(300.0f * SUPERVISOR_HZ));
    check(!s.latched, "does not spend the retry budget while hot");
    check(s.retries == 0u, "and counts no retries");
    check(s.phase == SUP_FAULT, "stays off until below the resume threshold");

    run(&s, &cool, false, true, 5);
    check(s.phase == SUP_RUNNING, "restarts once cool");
}

static void test_thermal_derating(void)
{
    printf("thermal derating\n");
    check(fabsf(supervisor_derated_limit(40.0f) - I_LIMIT_A) < 1e-6f,
          "full limit when cool");
    check(fabsf(supervisor_derated_limit(T_DERATE_START_C) - I_LIMIT_A) < 1e-6f,
          "full limit at the derate threshold");

    float mid = supervisor_derated_limit(
        0.5f * (T_DERATE_START_C + T_DERATE_END_C));
    check(fabsf(mid - 0.5f * I_LIMIT_A) < 1e-4f, "half limit at the midpoint");

    check(supervisor_derated_limit(T_DERATE_END_C) <= 0.0f,
          "zero limit at the end of the ramp");
    check(supervisor_derated_limit(200.0f) <= 0.0f, "and beyond it");
}

/* Derating to zero would leave the stage switching with no current for as
 * long as the temperature stayed up, so overtemperature is a fault. */
static void test_overtemperature_stops_the_stage(void)
{
    supervisor_state_t s;
    hal_meas_t day = sunlit();

    printf("overtemperature\n");
    supervisor_init(&s);
    run(&s, &day, false, true, 5);

    hal_meas_t hot = day;
    hot.t_ind = T_FAULT_C + 5.0f;
    run(&s, &hot, false, true, 1);
    check(s.phase == SUP_FAULT, "faults rather than derating to zero");
    check(!supervisor_wants_pwm(&s), "and disables the stage");
}

/* A short reads as 630 degC and an open trace as -95. Neither is a
 * temperature: the limit must stay nominal and the flag must rise. */
static void test_broken_sensor_does_not_fault(void)
{
    supervisor_state_t s;
    hal_meas_t m = sunlit();

    printf("sensor plausibility\n");
    supervisor_init(&s);
    run(&s, &m, false, true, 5);

    hal_meas_t shorted = m;
    shorted.t_ind = 630.0f;
    run(&s, &shorted, false, true, 5);
    check(s.phase == SUP_RUNNING, "a shorted sensor does not stop the stage");
    check(s.t_sensor_bad, "and is flagged");
    check(s.i_limit == I_LIMIT_A, "with the limit left at nominal");

    hal_meas_t open = m;
    open.t_ind = -95.0f;
    run(&s, &open, false, true, 5);
    check(s.t_sensor_bad, "an open trace is flagged too");

    run(&s, &m, false, true, 5);
    check(!s.t_sensor_bad, "and the flag clears when the reading returns");
}

int main(void)
{
    test_starts_stopped_and_needs_a_panel();
    test_waits_for_the_auxiliary_supply();
    test_panel_detection_needs_both_conditions();
    test_fault_recovers_then_latches();
    test_retry_budget_resets_after_a_clean_run();
    test_fault_recurring_after_each_restart_latches();
    test_overtemperature_waits_to_cool();
    test_thermal_derating();
    test_overtemperature_stops_the_stage();
    test_broken_sensor_does_not_fault();

    printf("\n%s\n", failures ? "FAILURES PRESENT" : "all checks passed");
    return failures != 0;
}
