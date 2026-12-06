/**
 * @file test_mppt.c
 * @brief Host tests for the tracker.
 *
 * A synthetic power curve is all the feedback the tracker needs, and no
 * converter dynamics enter. How the reference interacts with a voltage loop
 * that takes time to settle is covered by the HITL.
 *
 *     cc -std=c11 -Iinclude test/test_mppt.c src/mppt.c -lm -o /tmp/t
 */
#include <math.h>
#include <stdio.h>

#include "mppt.h"
#include "params.h"

static int failures;

static void check(int condition, const char *what)
{
    printf("  %-58s %s\n", what, condition ? "ok" : "FAIL");
    failures += !condition;
}

/* Single-peak array power against panel voltage, maximum at 48.5 V. Smooth
 * and unimodal, as P&O assumes. */
static float curve(float v)
{
    float x = (v - 48.5f) / 12.0f;
    float p = 275.0f * (1.0f - x * x);
    return p > 0.0f ? p : 0.0f;
}

static float settle(mppt_state_t *s, int steps)
{
    for (int i = 0; i < steps; i++) {
        mppt_step(s, curve(s->v_ref));
    }
    return s->v_ref;
}

static void test_first_step_takes_no_action(void)
{
    mppt_state_t s;
    printf("priming\n");
    mppt_init(&s, 55.0f);
    float v = mppt_step(&s, curve(55.0f));
    check(fabsf(v - 55.0f) < 1e-6f, "first call records power without moving");
}

static void test_converges_from_either_side(void)
{
    mppt_state_t s;
    printf("convergence\n");

    mppt_init(&s, 60.0f);
    float from_above = settle(&s, 400);
    check(fabsf(from_above - 48.5f) < 2.0f * MPPT_STEP_V,
          "reaches the peak from open circuit");

    /* Starts at 40 V. The synthetic curve reaches zero at 36.5 V, and a
     * start there hits a known limitation (test_stalls_on_a_power_plateau). */
    mppt_init(&s, 40.0f);
    float from_below = settle(&s, 400);
    check(fabsf(from_below - 48.5f) < 2.0f * MPPT_STEP_V,
          "reaches the peak from low voltage");
}

/* At the peak the tracker steps, loses power and reverses. The expected
 * dither is three points wide. A wider excursion would mean the reversal
 * logic is not catching. */
static void test_dithers_narrowly_at_the_peak(void)
{
    mppt_state_t s;
    printf("steady state\n");
    mppt_init(&s, 48.5f);
    settle(&s, 200);

    float lo = 1e9f, hi = -1e9f;
    for (int i = 0; i < 60; i++) {
        mppt_step(&s, curve(s.v_ref));
        if (s.v_ref < lo) { lo = s.v_ref; }
        if (s.v_ref > hi) { hi = s.v_ref; }
    }
    check(hi - lo <= 3.0f * MPPT_STEP_V, "dither stays within three steps");
    check(fabsf(0.5f * (hi + lo) - 48.5f) < 2.0f * MPPT_STEP_V,
          "and stays centred on the peak");
}

static void test_reference_stays_in_range(void)
{
    mppt_state_t s;
    printf("reference limits\n");

    /* A curve rising monotonically towards high voltage drives the tracker
     * against its upper limit, which must hold below Voc at -20 C. */
    mppt_init(&s, 60.0f);
    for (int i = 0; i < 500; i++) {
        mppt_step(&s, s.v_ref);
    }
    check(s.v_ref <= V_REF_MAX_V + 1e-6f, "never exceeds the upper limit");

    mppt_init(&s, 31.0f);
    for (int i = 0; i < 500; i++) {
        mppt_step(&s, -s.v_ref);
    }
    check(s.v_ref >= V_REF_MIN_V - 1e-6f, "never falls below the lower limit");
}

/* When irradiance falls between perturbations, the tracker cannot tell the
 * power drop from a bad step and reverses. The test checks that it recovers
 * once conditions hold. */
static void test_recovers_after_an_irradiance_change(void)
{
    mppt_state_t s;
    printf("irradiance change\n");
    mppt_init(&s, 48.5f);
    settle(&s, 200);

    for (int i = 0; i < 20; i++) {
        mppt_step(&s, 0.4f * curve(s.v_ref));
    }
    for (int i = 0; i < 400; i++) {
        mppt_step(&s, curve(s.v_ref));
    }
    check(fabsf(s.v_ref - 48.5f) < 2.0f * MPPT_STEP_V,
          "returns to the peak after the transient");
}

/* Where the array delivers nothing, two readings of zero carry no gradient.
 * Reversing on that tie leaves the reference alternating between two points.
 * mppt_step therefore keeps its direction below P_ZERO_W, which lets the
 * downward walk set up by mppt_init take place.
 *
 * This is the cold start. The stage comes up with the panel at open circuit,
 * the lower duty limit holds d*V_pv at V_bus and no current flows. The
 * tracker then sees zero on both sides of every perturbation. Without the
 * P_ZERO_W rule the HITL sat there for 5131 frames, and the escape frame
 * moved from 6054 to 2727 for a 0.1 per cent change in irradiance. The
 * escape came from rounding, and the startup time was not designed. */
static void test_walks_down_where_there_is_no_power(void)
{
    mppt_state_t s;
    printf("no power at all\n");

    /* 61 V is above the curve's positive region. The first readings are
     * exactly zero, as at open circuit. */
    mppt_init(&s, 61.0f);
    const float start = s.v_ref;

    /* Five calls: one primes without moving and four step down. Power stays
     * zero until the reference crosses 60.5 V, and the walk can only come
     * from the kept direction. */
    settle(&s, 5);
    check(fabsf((start - s.v_ref) - 4.0f * MPPT_STEP_V) < 1e-5f,
          "walks down rather than dithering in place");

    settle(&s, 400);
    check(fabsf(s.v_ref - 48.5f) < 2.0f * MPPT_STEP_V,
          "and settles at the peak from there");
}

/* A plateau with real power is a known limitation, left unfixed. P&O only
 * compares two power readings. Where power is flat but real, it cannot tell
 * a good step from a bad one and reverses every period. At the peak the
 * reversal on equality gives a narrow dither. On a plateau the same rule
 * pins the reference in place, and the algorithm cannot tell the two apart.
 *
 * At dawn the array delivers a few watts, far above P_ZERO_W, while the
 * power difference across one 0.25 V step falls below measurement noise.
 * Case (d) of the HITL matrix measures this, and the duty sweep hook is the
 * mitigation if it proves expensive. */
static void test_stalls_on_a_power_plateau(void)
{
    mppt_state_t s;
    printf("known limitation\n");

    /* Constant power, well above the zero-power threshold, fed directly so
     * that the plateau is exact. */
    const float plateau_w = 50.0f;
    mppt_init(&s, 40.0f);
    const float start = s.v_ref;
    for (int i = 0; i < 400; i++) {
        mppt_step(&s, plateau_w);
    }
    check(plateau_w > P_ZERO_W,
          "the plateau is above the zero-power threshold");
    check(fabsf(s.v_ref - start) <= MPPT_STEP_V + 1e-6f,
          "stays put where real power carries no gradient");
}

/* Two-peak array power, the shape a conducting bypass diode makes. The
 * heights are the ones HITL case (c) measured on shade_20_3x28: a global
 * peak of 186.9 W at 31.9 V, above the 30 V clamp and reachable, and a
 * local one of 62.5 W at 51.0 V where perturb and observe settles. The
 * measured numbers tie this test to the scenario that motivated the sweep. */
static float two_peak_curve(float v)
{
    float a = (v - 31.9f) / 6.0f;
    float b = (v - 51.0f) / 9.0f;
    float pa = 186.9f * (1.0f - a * a);
    float pb = 62.5f * (1.0f - b * b);
    float p = pa > pb ? pa : pb;
    return p > 0.0f ? p : 0.0f;
}

static void test_po_alone_locks_on_the_local_peak(void)
{
    mppt_state_t s;
    printf("two peaks, without a sweep\n");
    /* Descending from open circuit, which is what the cold start does. */
    mppt_init(&s, V_REF_MAX_V);
    for (int i = 0; i < 2000; i++) {
        mppt_step(&s, two_peak_curve(s.v_ref));
    }
    check(fabsf(s.v_ref - 51.0f) < 2.0f * MPPT_STEP_V,
          "perturb and observe settles on the local peak");
    check(two_peak_curve(s.v_ref) < 100.0f,
          "and gives up more than half the available power");
}

static void test_sweep_finds_the_taller_hill(void)
{
    mppt_state_t s;
    printf("two peaks, with a sweep\n");
    mppt_init(&s, V_REF_MAX_V);
    for (int i = 0; i < 2000; i++) {
        mppt_step(&s, two_peak_curve(s.v_ref));
    }
    mppt_request_sweep(&s);
    check(!mppt_sweeping(&s), "a request does not start the sweep by itself");
    mppt_step(&s, two_peak_curve(s.v_ref));
    check(mppt_sweeping(&s), "the next step does");

    /* 33 points at MPPT_SWEEP_DWELL periods each, then let P&O refine. */
    for (int i = 0; i < 200; i++) {
        mppt_step(&s, two_peak_curve(s.v_ref));
    }
    check(!mppt_sweeping(&s), "the sweep terminates");
    check(fabsf(s.v_ref - 31.9f) < 3.0f * MPPT_STEP_V,
          "and hands the tracker the global peak");
    check(two_peak_curve(s.v_ref) > 180.0f,
          "recovering the power the local peak gave up");
}

static void test_sweep_visits_the_floor_and_the_ceiling(void)
{
    mppt_state_t s;
    int at_floor = 0, at_ceiling = 0, points = 0;
    float last = -1.0f;
    printf("sweep coverage\n");
    mppt_init(&s, 45.0f);
    mppt_step(&s, two_peak_curve(s.v_ref));
    mppt_request_sweep(&s);
    for (int i = 0; i < 400 ; i++) {
        mppt_step(&s, two_peak_curve(s.v_ref));
        if (!mppt_sweeping(&s)) {
            break;
        }
        if (s.v_ref != last) {
            points++;
            last = s.v_ref;
        }
        if (fabsf(s.v_ref - V_REF_MIN_V) < 1e-6f) {
            at_floor = 1;
        }
        if (fabsf(s.v_ref - V_REF_MAX_V) < 1e-6f) {
            at_ceiling = 1;
        }
    }
    check(at_ceiling, "the sweep samples the upper limit");
    /* The sweep ends when the reference reaches the floor, which is then
     * visited with any step size. */
    check(at_floor, "and the lower limit");
    check(points == 33, "33 points, one per volt inclusive");
}

static void test_sweep_is_inert_until_asked(void)
{
    mppt_state_t a, b;
    int same = 1;
    printf("no sweep, no change\n");
    mppt_init(&a, 55.0f);
    mppt_init(&b, 55.0f);
    for (int i = 0; i < 500; i++) {
        float va = mppt_step(&a, curve(a.v_ref));
        float vb = mppt_step(&b, curve(b.v_ref));
        same &= (fabsf(va - vb) < 1e-9f);
    }
    check(same, "an unrequested sweep leaves the walk untouched");
    check(!mppt_sweeping(&a), "and the tracker never reports sweeping");
}

int main(void)
{
    test_first_step_takes_no_action();
    test_converges_from_either_side();
    test_dithers_narrowly_at_the_peak();
    test_reference_stays_in_range();
    test_recovers_after_an_irradiance_change();
    test_walks_down_where_there_is_no_power();
    test_stalls_on_a_power_plateau();
    test_po_alone_locks_on_the_local_peak();
    test_sweep_finds_the_taller_hill();
    test_sweep_visits_the_floor_and_the_ceiling();
    test_sweep_is_inert_until_asked();

    printf("\n%s\n", failures ? "FAILURES PRESENT" : "all checks passed");
    return failures != 0;
}
