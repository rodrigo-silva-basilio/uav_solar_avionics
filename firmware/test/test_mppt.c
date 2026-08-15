/**
 * @file test_mppt.c
 * @brief Host tests for the tracker.
 *
 * Unlike the control loop, the tracker can be tested properly here: a
 * synthetic power curve is exactly the feedback it needs, and nothing about
 * converter dynamics enters. What is not covered is how the reference
 * interacts with a voltage loop that takes time to settle, which is the
 * HITL's business.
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

/* Single-peak array power against panel voltage, maximum at 48.5 V. Shape
 * matters more than realism: a smooth unimodal curve is what P&O assumes. */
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

    /* 40 V rather than 36: the synthetic curve reaches zero at 36.5 V, and
     * a start on that plateau exposes a real limitation rather than a
     * convergence failure. See test_stalls_on_a_power_plateau. */
    mppt_init(&s, 40.0f);
    float from_below = settle(&s, 400);
    check(fabsf(from_below - 48.5f) < 2.0f * MPPT_STEP_V,
          "reaches the peak from low voltage");
}

/* At the peak the tracker cannot sit still: it steps, loses power, reverses.
 * Three points wide is the expected signature, and a wider excursion would
 * mean the reversal logic is not catching. */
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

/* Irradiance falling between perturbations makes power drop for a reason the
 * tracker cannot distinguish from a bad step, so it reverses. The test is
 * that it recovers once conditions hold, not that it never gets it wrong. */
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

/* Where the array delivers nothing at all, two readings of zero carry no
 * gradient, and reversing on that tie leaves the reference alternating
 * between two points instead of walking. mppt_step therefore keeps its
 * direction below P_ZERO_W, which is what lets the downward walk mppt_init
 * intends actually happen.
 *
 * This is the cold start. The stage comes up with the panel at open circuit,
 * the lower duty limit holds d*V_pv at V_bus, and no current flows, so the
 * tracker sees zero on both sides of every perturbation. Before the rule was
 * qualified the HITL sat there for 5131 frames, and the frame it escaped on
 * moved from 6054 to 2727 for a 0.1 per cent change in irradiance: the
 * escape was rounding, not physics, so the startup time was not a designed
 * quantity at all. */
static void test_walks_down_where_there_is_no_power(void)
{
    mppt_state_t s;
    printf("no power at all\n");

    /* 61 V is above the curve's positive region, so the first readings are
     * exactly zero, as they are at open circuit. */
    mppt_init(&s, 61.0f);
    const float start = s.v_ref;

    /* Five calls: one primes without moving, four step down. Power stays
     * zero until the reference crosses 60.5 V, so the walk has to come from
     * the direction being kept rather than from any gradient. */
    settle(&s, 5);
    check(fabsf((start - s.v_ref) - 4.0f * MPPT_STEP_V) < 1e-5f,
          "walks down rather than dithering in place");

    settle(&s, 400);
    check(fabsf(s.v_ref - 48.5f) < 2.0f * MPPT_STEP_V,
          "and settles at the peak from there");
}

/* A plateau is a different thing from no power, and this one is not fixed.
 * Perturb and observe compares two power readings and has nothing else to go
 * on, so where power is flat but real it cannot tell a good step from a bad
 * one and reverses every period. The reversal on equality is deliberate and
 * correct at the peak, where it produces a narrow dither; on a plateau the
 * same rule pins the reference in place, and from inside the algorithm the
 * two cases are indistinguishable.
 *
 * This is not academic. At dawn the array delivers a few watts, which is far
 * above P_ZERO_W, and the power difference across one 0.25 V step still
 * falls below measurement noise. Case (d) of the HITL matrix is where it
 * gets measured, and the duty sweep hook exists as the mitigation if it
 * proves expensive. */
static void test_stalls_on_a_power_plateau(void)
{
    mppt_state_t s;
    printf("known limitation\n");

    /* Constant power, well above the zero-power threshold, fed directly
     * rather than through curve() so the plateau is exact. */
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

int main(void)
{
    test_first_step_takes_no_action();
    test_converges_from_either_side();
    test_dithers_narrowly_at_the_peak();
    test_reference_stays_in_range();
    test_recovers_after_an_irradiance_change();
    test_walks_down_where_there_is_no_power();
    test_stalls_on_a_power_plateau();

    printf("\n%s\n", failures ? "FAILURES PRESENT" : "all checks passed");
    return failures != 0;
}
