/**
 * @file control.c
 * @brief Cascaded voltage and current loops with a minimum selector.
 */
#include "control.h"

#include <math.h>

#include "params.h"

#define PI_F 3.14159265358979f

static notch_coeffs_t g_notch;
static bool g_notch_ready;

static float clampf(float x, float lo, float hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

notch_coeffs_t control_notch_coeffs(float f0_hz, float zeta_z, float zeta_p,
                                    float ts_s)
{
    /* Prewarped bilinear transform. Without prewarping the null lands at
     * 1005 Hz instead of 1040 Hz, outside a notch only ~21 Hz wide. */
    const float w0 = (2.0f / ts_s) * tanf(PI_F * f0_hz * ts_s);
    const float k  = 2.0f / ts_s;

    const float num0 = k * k + 2.0f * zeta_z * w0 * k + w0 * w0;
    const float num1 = 2.0f * (w0 * w0 - k * k);
    const float num2 = k * k - 2.0f * zeta_z * w0 * k + w0 * w0;

    const float den0 = k * k + 2.0f * zeta_p * w0 * k + w0 * w0;
    const float den1 = num1;
    const float den2 = k * k - 2.0f * zeta_p * w0 * k + w0 * w0;

    notch_coeffs_t c;
    c.b0 = num0 / den0;
    c.b1 = num1 / den0;
    c.b2 = num2 / den0;
    c.a1 = den1 / den0;
    c.a2 = den2 / den0;
    return c;
}

/* Direct form II transposed. With poles at radius 0.88 and zeros at 0.99,
 * single precision is enough. */
static float notch_apply(control_state_t *s, float x)
{
    const float y = g_notch.b0 * x + s->notch_x1;
    s->notch_x1 = g_notch.b1 * x - g_notch.a1 * y + s->notch_x2;
    s->notch_x2 = g_notch.b2 * x - g_notch.a2 * y;
    return y;
}

void control_init(control_state_t *s)
{
    if (!g_notch_ready) {
        g_notch = control_notch_coeffs(NOTCH_F0_HZ, NOTCH_ZETA_Z,
                                       NOTCH_ZETA_P, CONTROL_PERIOD_S);
        g_notch_ready = true;
    }

    s->integ_cv = 0.0f;
    s->integ_cc = 0.0f;
    s->notch_x1 = 0.0f;
    s->notch_x2 = 0.0f;
    s->duty     = 0.0f;
    s->d_min    = 0.0f;
    s->cc_active = false;
}

float control_step(control_state_t *s, const hal_meas_t *m,
                   float v_pv_ref, float i_limit)
{
    /* Since the plant gain is negative (more duty pulls v_pv down), the
     * error is measured minus reference. With the sign the other way round the
     * operating point runs to Voc within milliseconds. */
    const float e_v = m->v_pv - v_pv_ref;
    s->integ_cv += KI_CV_PER_CYCLE * e_v;

    /* Notch in series with the integrator, as in the loop model:
     * L(s) = -KI/s * P(s) * N(s) * H(s) * exp(-s*Td). */
    const float d_cv = notch_apply(s, s->integ_cv);

    const float e_i = i_limit - m->i_out;
    s->integ_cc += KI_CC_PER_CYCLE * e_i;
    const float d_cc = s->integ_cc;

    float d = d_cv < d_cc ? d_cv : d_cc;
    s->cc_active = (d_cc <= d_cv);

    /* Below V_bus/V_pv the inductor current reverses, and the current sense
     * amplifiers cannot see a negative current. */
    s->d_min = clampf(m->v_pv > 1.0f ? m->v_bus / m->v_pv + D_MIN_MARGIN : 0.0f,
                      0.0f, D_MAX);
    d = clampf(d, s->d_min, D_MAX);

    /* Anti-windup by clamping. Back-calculation made the two loops take
     * turns every cycle and the cold start stalled. The ceiling keeps the
     * losing integrator just above the applied duty. The floor stops an
     * integrator held off by d_min (reference above Voc, or the limit
     * derated to zero) from winding down without bound. It does not bind on
     * a cold start, where both integrators start at zero and rise. */
    const float ceiling = d + AW_MARGIN;
    s->integ_cv = clampf(s->integ_cv, 0.0f, ceiling);
    s->integ_cc = clampf(s->integ_cc, 0.0f, ceiling);

    s->duty = d;
    return d;
}
