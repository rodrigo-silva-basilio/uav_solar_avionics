/**
 * @file bench.c
 * @brief Bench firmware for the PDU board, driven entirely over SWD.
 *
 * No UART adapter is needed. Commands are written into g_cmd and results
 * read from g_out with OpenOCD (tools/bench.py wraps both), while the core
 * keeps running. Built with MCU=board for the PDU, or MCU=nucleo to rehearse.
 *
 * What it does every control period (10 kHz, paced by the ADC as in the
 * flight firmware): read all channels, apply the safety checks below, move
 * the duty one step towards the command, and every 1000 periods publish the
 * averages of the last 1000 readings.
 *
 * Open loop only. No control law, no tracker: the bench tests here are
 * calibration, first switching at fixed duty, and the output voltage check
 * Vout = D * Vin with no load.
 *
 * Safety, in order of the hazard each one covers:
 *  - Enable is refused unless g_cmd.magic holds BENCH_MAGIC, so a stray
 *    write cannot start switching.
 *  - Enable is refused if V_BUS is above 2 V. With the supply on J5 and the
 *    stage switching, the converter runs backwards as a boost and drives
 *    the panel side to V_BUS / D: 24 V at 20 % duty is 120 V on 100 V parts.
 *  - Switching stops if V_PV exceeds 32 V, the bench supply's 30 V ceiling
 *    plus margin. A rising V_PV with the supply below that can only be the
 *    reverse boost above.
 *  - Switching stops above 3 A out or 1 A in. The bench supply limit is the
 *    primary protection; this is the second.
 *  - Duty is limited to 60 % and slews at 0.1 % per millisecond, so a
 *    command from 10 % to 50 % takes 0.4 s rather than one period, which
 *    keeps the output LC from ringing to twice the step at no load.
 *  - The hardware trip (COMP1 into HRTIM fault 4) stays armed throughout.
 *
 * Nucleo or board. Never linked into the flight build.
 */
#include "hal.h"
#include "params.h"

#include "stm32g474xx.h"

#define BENCH_MAGIC         0xBE7C0001u
#define DUTY_MAX_PERMILLE   600u
#define SLEW_PERMILLE_PER_MS 1u
#define V_BUS_ENABLE_MAX_V  2.0f
#define V_PV_MAX_V          32.0f
#define I_OUT_MAX_A         3.0f
#define I_PV_MAX_A          1.0f
#define AVG_N               1000u       /* 0.1 s at 10 kHz */

enum {
    TRIP_NONE = 0,
    TRIP_HW_FAULT = 1,          /* COMP1 into the HRTIM */
    TRIP_V_PV_HIGH = 2,         /* reverse boost or supply too high */
    TRIP_I_OUT_HIGH = 3,
    TRIP_I_PV_HIGH = 4,
    TRIP_REFUSED_V_BUS = 5,     /* enable asked with voltage on J5 */
    TRIP_REFUSED_MAGIC = 6,     /* enable asked without the magic word */
};

/* Written by the host. All 32-bit so that mww reaches each field. */
typedef struct {
    uint32_t magic;
    uint32_t duty_permille;     /* commanded, clamped to DUTY_MAX_PERMILLE */
    uint32_t enable;            /* 1 to switch, 0 to stop */
    uint32_t clear_trip;        /* write 1 to clear a latched trip */
} bench_cmd_t;

/* Read by the host. Averages over the last AVG_N periods. */
typedef struct {
    uint32_t publish_count;     /* increments every 0.1 s: alive check */
    int32_t  v_pv_mv;
    int32_t  i_pv_ma;
    int32_t  v_bus_mv;
    int32_t  i_out_ma;
    int32_t  t_ind_mc;          /* milli degrees C */
    uint32_t pgood;
    uint32_t fault;             /* hal_fault_active() now */
    uint32_t pwm_on;
    uint32_t duty_applied_permille;
    uint32_t trip;              /* TRIP_* latched until clear_trip */
    uint32_t idcode;            /* DBGMCU_IDCODE of this part */
    uint32_t overruns;
} bench_out_t;

volatile bench_cmd_t g_cmd;
volatile bench_out_t g_out;

extern volatile uint32_t hal_tick_overruns;

static void stop(uint32_t reason, bool *pwm_on)
{
    hal_pwm_disable();
    *pwm_on = false;
    if (g_out.trip == TRIP_NONE) {
        g_out.trip = reason;
    }
    g_cmd.enable = 0u;
}

int main(void)
{
    hal_init();
    g_out.idcode = DBGMCU->IDCODE;

    hal_meas_t m;
    bool pwm_on = false;
    uint32_t duty = 0u;             /* applied, permille */
    uint32_t slew_div = 0u;
    uint32_t n = 0u;
    float s_vpv = 0.0f, s_ipv = 0.0f, s_vbus = 0.0f, s_iout = 0.0f, s_t = 0.0f;
    uint32_t hb = 0u;

    hal_write_duty(0.0f);

    for (;;) {
        hal_wait_tick();
        hal_read_all(&m);

        if (g_cmd.clear_trip != 0u) {
            g_cmd.clear_trip = 0u;
            hal_fault_clear();
            g_out.trip = TRIP_NONE;
        }

        /* Protection first, every period. */
        if (pwm_on) {
            if (hal_fault_active()) {
                stop(TRIP_HW_FAULT, &pwm_on);
            } else if (m.v_pv > V_PV_MAX_V) {
                stop(TRIP_V_PV_HIGH, &pwm_on);
            } else if (m.i_out > I_OUT_MAX_A) {
                stop(TRIP_I_OUT_HIGH, &pwm_on);
            } else if (m.i_pv > I_PV_MAX_A) {
                stop(TRIP_I_PV_HIGH, &pwm_on);
            }
        }

        /* Enable and disable requests. */
        if (!pwm_on && g_cmd.enable == 1u && g_out.trip == TRIP_NONE) {
            if (g_cmd.magic != BENCH_MAGIC) {
                stop(TRIP_REFUSED_MAGIC, &pwm_on);
            } else if (m.v_bus > V_BUS_ENABLE_MAX_V) {
                stop(TRIP_REFUSED_V_BUS, &pwm_on);
            } else {
                duty = 0u;
                hal_write_duty(0.0f);
                hal_precharge_bootstrap();
                hal_pwm_enable();
                pwm_on = true;
            }
        } else if (pwm_on && g_cmd.enable != 1u) {
            hal_pwm_disable();
            pwm_on = false;
        }

        /* Slew the applied duty towards the command, 1 permille per ms. */
        uint32_t target = g_cmd.duty_permille;
        if (target > DUTY_MAX_PERMILLE) {
            target = DUTY_MAX_PERMILLE;
        }
        if (!pwm_on) {
            duty = 0u;
        } else if (++slew_div >= 10u) {
            slew_div = 0u;
            if (duty + SLEW_PERMILLE_PER_MS <= target) {
                duty += SLEW_PERMILLE_PER_MS;
            } else if (duty > target + SLEW_PERMILLE_PER_MS) {
                duty -= SLEW_PERMILLE_PER_MS;
            } else {
                duty = target;
            }
        }
        hal_write_duty((float)duty * 0.001f);

        /* Averages. */
        s_vpv += m.v_pv;
        s_ipv += m.i_pv;
        s_vbus += m.v_bus;
        s_iout += m.i_out;
        s_t += m.t_ind;
        if (++n >= AVG_N) {
            const float k = 1000.0f / (float)AVG_N;
            g_out.v_pv_mv = (int32_t)(s_vpv * k);
            g_out.i_pv_ma = (int32_t)(s_ipv * k);
            g_out.v_bus_mv = (int32_t)(s_vbus * k);
            g_out.i_out_ma = (int32_t)(s_iout * k);
            g_out.t_ind_mc = (int32_t)(s_t * k);
            g_out.pgood = hal_pgood() ? 1u : 0u;
            g_out.fault = hal_fault_active() ? 1u : 0u;
            g_out.pwm_on = pwm_on ? 1u : 0u;
            g_out.duty_applied_permille = duty;
            g_out.overruns = hal_tick_overruns;
            g_out.publish_count++;
            s_vpv = s_ipv = s_vbus = s_iout = s_t = 0.0f;
            n = 0u;

            /* Heartbeat at 2.5 Hz, fault LED while a trip is latched. */
            hb++;
            hal_led_heartbeat((hb & 2u) != 0u);
            hal_led_fault(g_out.trip != TRIP_NONE);
        }
    }
}
