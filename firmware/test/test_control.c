/**
 * @file test_control.c
 * @brief Host tests for the control law. Build and run on the PC.
 *
 * What can be checked without a plant, and what cannot. The loop is a
 * difference equation, so its sign and gain are exactly checkable here
 * against the values the frequency-domain model produced. Anything requiring
 * the converter to respond to the duty it was given is not: regulation,
 * settling and cold start belong to the hardware-in-the-loop matrix.
 *
 * One subtlety governs how these are written. The returned duty is clamped
 * below by V_bus/V_pv, and from a zeroed integrator that limit binds for the
 * first several hundred cycles, so the pin says d_min no matter what the loop
 * is doing. The loop is therefore observed through integ_cv. That is not only
 * a testing artefact: it means a real cold start runs at the lower limit
 * until the integrator climbs past V_bus/V_pv.
 *
 *     cc -std=c11 -Iinclude test/test_control.c src/control.c -lm -o /tmp/t
 */
#include <math.h>
#include <stdio.h>

#include "control.h"
#include "params.h"

static int failures;

static void check(int condition, const char *what)
{
    printf("  %-58s %s\n", what, condition ? "ok" : "FAIL");
    failures += !condition;
}

static hal_meas_t nominal(void)
{
    hal_meas_t m = { .v_pv = 48.0f, .i_pv = 5.85f,
                     .v_bus = 24.0f, .i_out = 6.1f, .t_ind = 40.0f };
    return m;
}

/* The plant gain is negative, so panel voltage below the reference must lower
 * duty. Reversing this drives the operating point to open circuit within
 * milliseconds while presenting as a hardware fault. */
static void test_sign(void)
{
    control_state_t s;
    hal_meas_t m = nominal();

    printf("sign convention\n");
    control_init(&s);
    control_step(&s, &m, 50.0f, I_LIMIT_A);
    check(s.integ_cv < 0.0f, "panel below reference lowers duty");

    control_init(&s);
    control_step(&s, &m, 46.0f, I_LIMIT_A);
    check(s.integ_cv > 0.0f, "panel above reference raises duty");
}

/* The discrete gain must equal what the frequency-domain model placed at a
 * 100 Hz crossover, or the phase margins computed there do not apply. */
static void test_gain(void)
{
    control_state_t s;
    hal_meas_t m = nominal();

    printf("integrator gain\n");
    control_init(&s);
    control_step(&s, &m, 46.0f, I_LIMIT_A);
    float per_volt = s.integ_cv / 2.0f;
    check(fabsf(per_volt - KI_CV_PER_CYCLE) < 1e-9f,
          "matches KI_CV times the control period");
}

/* Below V_bus/V_pv the inductor current reverses and the unidirectional
 * shunts read zero, so the limit is computed live rather than fixed. */
static void test_d_min_tracks_measurements(void)
{
    control_state_t s;
    hal_meas_t m = nominal();

    printf("lower duty limit\n");
    control_init(&s);
    control_step(&s, &m, 48.0f, I_LIMIT_A);
    check(fabsf(s.d_min - (24.0f / 48.0f + D_MIN_MARGIN)) < 1e-6f,
          "follows v_bus over v_pv at 48 V");

    m.v_pv = 36.0f;
    control_step(&s, &m, 36.0f, I_LIMIT_A);
    check(fabsf(s.d_min - (24.0f / 36.0f + D_MIN_MARGIN)) < 1e-6f,
          "follows v_bus over v_pv at 36 V");

    m.v_pv = 0.0f;
    control_step(&s, &m, 36.0f, I_LIMIT_A);
    check(s.d_min >= 0.0f && s.d_min <= D_MAX, "stays bounded at zero volts");
}

/* Only that the current loop wins the selector. Whether it regulates to the
 * limit needs a plant that responds, which is the HITL's job. */
static void test_selector_prefers_lower_duty(void)
{
    control_state_t s;
    hal_meas_t m = nominal();

    printf("minimum selector\n");
    control_init(&s);
    for (int i = 0; i < 2000; i++) {
        control_step(&s, &m, 40.0f, I_LIMIT_A);
    }
    float cv_only = s.duty;
    check(!s.cc_active, "current loop stays out of the way when under limit");

    control_init(&s);
    m.i_out = 20.0f;
    for (int i = 0; i < 2000; i++) {
        control_step(&s, &m, 40.0f, I_LIMIT_A);
    }
    check(s.cc_active, "current loop takes over when over limit");
    check(s.duty < cv_only, "and asks for less duty than the voltage loop");
}

/* The zero pair is lightly damped, so the null is only about 21 Hz wide.
 * Bilinear discretisation without prewarping shifts it near 1080 Hz, which
 * misses entirely while still costing cycles every period. */
static void test_notch_lands_on_target(void)
{
    notch_coeffs_t c = control_notch_coeffs(NOTCH_F0_HZ, NOTCH_ZETA_Z,
                                            NOTCH_ZETA_P, CONTROL_PERIOD_S);
    double best_f = 0.0, best_mag = 1e9;

    printf("notch placement\n");
    for (double f = 900.0; f <= 1200.0; f += 0.5) {
        double w = 2.0 * 3.14159265358979 * f * CONTROL_PERIOD_S;
        double nr = c.b0 + c.b1 * cos(w) + c.b2 * cos(2 * w);
        double ni = -c.b1 * sin(w) - c.b2 * sin(2 * w);
        double dr = 1.0 + c.a1 * cos(w) + c.a2 * cos(2 * w);
        double di = -c.a1 * sin(w) - c.a2 * sin(2 * w);
        double mag = sqrt((nr * nr + ni * ni) / (dr * dr + di * di));
        if (mag < best_mag) { best_mag = mag; best_f = f; }
    }
    check(fabs(best_f - NOTCH_F0_HZ) < 5.0, "null within 5 Hz of 1040 Hz");
    check(20.0 * log10(best_mag) < -20.0, "attenuates by more than 20 dB");
}

int main(void)
{
    test_sign();
    test_gain();
    test_d_min_tracks_measurements();
    test_selector_prefers_lower_duty();
    test_notch_lands_on_target();

    printf("\n%s\n", failures ? "FAILURES PRESENT" : "all checks passed");
    return failures != 0;
}
