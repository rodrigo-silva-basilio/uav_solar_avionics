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
    /* Prewarp so the null lands on f0 rather than where the bilinear map
     * happens to put it. At this sample rate the warping is about 4 per cent,
     * which would place the null near 1080 Hz. The notch is roughly
     * 2 * zeta_z * f0 wide, so about 21 Hz: a 40 Hz error misses it entirely
     * and leaves a biquad that costs cycles and attenuates nothing. */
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

/** Direct form II transposed. Poles sit at radius 0.88 and zeros at 0.99,
 *  both far enough inside the unit circle for single precision. */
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

    /* Zero, not an estimate of the operating point. The cold start is a
     * tested case rather than an edge case, so it begins the same way every
     * time and the HITL result means something. */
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
    /* The plant gain is negative: more duty draws more current from the array
     * and pulls its voltage down. So the error is formed as measured minus
     * reference, and the integrator adds rather than subtracts. Reversing
     * this sends the operating point to open circuit within milliseconds and
     * presents exactly like a hardware fault, which is why it is the first
     * thing to check if bring-up goes wrong. */
    const float e_v = m->v_pv - v_pv_ref;
    s->integ_cv += KI_CV_PER_CYCLE * e_v;

    /* Notch in series with the integrator, matching the loop the margins were
     * computed for: L(s) = -KI/s * P(s) * N(s) * sensor(s) * exp(-s*Td). */
    const float d_cv = notch_apply(s, s->integ_cv);

    const float e_i = i_limit - m->i_out;
    s->integ_cc += KI_CC_PER_CYCLE * e_i;
    const float d_cc = s->integ_cc;

    /* Whichever loop asks for less duty wins. */
    float d = d_cv < d_cc ? d_cv : d_cc;
    s->cc_active = (d_cc <= d_cv);

    /* Below V_bus/V_pv the inductor current reverses. The shunt amplifiers
     * have their reference at ground, so a reversed current reads as zero and
     * the firmware goes blind to a condition it needs to see. At the nominal
     * operating point the ratio is 24/48 and the duty sits near 0.51, so this
     * limit is roughly one point away from normal running and binds routinely
     * at low irradiance. It is computed live because it moves with both
     * measurements. */
    s->d_min = clampf(m->v_pv > 1.0f ? m->v_bus / m->v_pv + D_MIN_MARGIN : 0.0f,
                      0.0f, D_MAX);
    d = clampf(d, s->d_min, D_MAX);

    /* Cap the integrators just above what was applied, rather than back
     * calculating. Bumpless reconstruction makes the two loops alternate
     * every cycle so neither accumulates, and the cold start then stalls
     * short of the maximum power point. Both are capped against d, which
     * covers windup against the lower limit as well as the upper one; the
     * lower is the easier of the two to overlook. */
    const float ceiling = d + AW_MARGIN;
    if (s->integ_cv > ceiling) {
        s->integ_cv = ceiling;
    }
    if (s->integ_cc > ceiling) {
        s->integ_cc = ceiling;
    }

    s->duty = d;
    return d;
}
