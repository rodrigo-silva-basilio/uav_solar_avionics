/**
 * @file bringup_adc.c
 * @brief Check of HAL layer 2 (ADC triggered by the HRTIM) on the
 *        Nucleo-G474RE, with no wiring.
 *
 * Three things are checked, each against a number that does not come from
 * the code under test:
 *
 *  1. Cadence. hal_wait_tick returns on each end of sequence. A thousand of
 *     them must take exactly 100 ms, 17 000 000 TIM5 ticks, since both
 *     timers share one clock; and none may overrun.
 *
 *  2. Trigger position. At the end of the first sampling phase the HRTIM
 *     counter must sit a fixed, small distance past compare 3 (the midpoint
 *     of the on-time): 12.5 ADC cycles of sampling plus the trigger latency,
 *     about 2000 to 2600 counts of 184 ps. The distance must be the same at
 *     30 % and 50 % duty, which shows the trigger follows the duty. A
 *     trigger on the wrong source would give no conversions at all, or a
 *     distance unrelated to compare 3.
 *
 *  3. Conversion. The internal reference against its factory calibration,
 *     measured at 3.0 V. The ratio gives VDDA, which must come out near the
 *     Nucleo's 3.3 V: this checks clock, calibration and 12-bit scaling in
 *     one number. It reprograms ADC1, so it runs last and once.
 *
 * Not checked: the pin to channel mapping, which needs a known level on each
 * input and is test 1.7 on the board. On the Nucleo PA2 and PA3 also carry
 * the virtual COM port, so their readings below are the UART lines, not
 * analogue signals.
 *
 * Results on the ST-LINK virtual COM port (LPUART1, 115200 8N1), printed
 * every two seconds after the single run.
 *
 * Nucleo only. Never linked into the board build.
 */
#include "hal.h"
#include "params.h"

#include "stm32g474xx.h"

extern volatile uint32_t hal_tick_overruns;

#define TICKS_PER_CONTROL   17000u          /* 170 MHz x 100 us */
#define N_TICKS             1000u
#define VREFINT_CAL_ADDR    ((const volatile uint16_t *)0x1FFF75AAUL)
#define VREFINT_CAL_MV      3000u

/* ---- Virtual COM port --------------------------------------------------- */

static void uart_init(void)
{
    RCC->APB1ENR2 |= RCC_APB1ENR2_LPUART1EN;
    (void)RCC->APB1ENR2;
    GPIOA->AFR[0] = (GPIOA->AFR[0] & ~((0xFUL << 8) | (0xFUL << 12)))
                  | (12UL << 8) | (12UL << 12);
    GPIOA->MODER = (GPIOA->MODER & ~((3UL << 4) | (3UL << 6)))
                 | (2UL << 4) | (2UL << 6);
    LPUART1->BRR = 377778u;     /* 256 * 170 MHz / 115200 */
    LPUART1->CR1 = USART_CR1_TE | USART_CR1_UE;
}

static void uart_putc(char c)
{
    while (!(LPUART1->ISR & USART_ISR_TXE_TXFNF)) { }
    LPUART1->TDR = (uint8_t)c;
}

static void uart_puts(const char *s)
{
    while (*s) {
        uart_putc(*s++);
    }
}

static void uart_putu(uint32_t v)
{
    char b[10];
    unsigned i = 0;
    do {
        b[i++] = (char)('0' + (v % 10u));
        v /= 10u;
    } while (v != 0u);
    while (i != 0u) {
        uart_putc(b[--i]);
    }
}

static void uart_puti(int32_t v)
{
    if (v < 0) {
        uart_putc('-');
        uart_putu((uint32_t)(-v));
    } else {
        uart_putu((uint32_t)v);
    }
}

/* ---- Helpers ------------------------------------------------------------- */

static void tim5_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM5EN;
    (void)RCC->APB1ENR1;
    TIM5->PSC = 0;
    TIM5->ARR = 0xFFFFFFFFUL;
    TIM5->EGR = TIM_EGR_UG;
    TIM5->CR1 = TIM_CR1_CEN;
}

static void wait_us(uint32_t us)
{
    const uint32_t t0 = hal_micros();
    while ((hal_micros() - t0) < us) { }
}

static bool wait_isr(uint32_t flag)
{
    for (uint32_t i = 0; i < 2000000u; i++) {
        if (ADC1->ISR & flag) {
            return true;
        }
    }
    return false;
}

/* ---- Results, kept for reprinting --------------------------------------- */

static uint32_t r_burst, r_overruns, r_cndtr;
static bool     r_cadence_ok, r_cadence_ran;
static int32_t  r_dmin[2], r_dmax[2];
static uint32_t r_cmp3[2], r_n[2];
static bool     r_pos_ok;
static hal_meas_t r_meas;
static uint32_t r_vref_raw, r_vref_cal, r_vdda_mv;
static bool     r_vref_ok;

/* 1. Cadence. The first wait may find EOS already set from before the
 * test, so it is spent and the overrun counter reset after it. */
static void test_cadence(void)
{
    if (!wait_isr(ADC_ISR_EOS)) {
        r_cadence_ran = false;      /* the ADC never converted */
        return;
    }
    r_cadence_ran = true;
    hal_wait_tick();
    hal_tick_overruns = 0;
    const uint32_t t0 = TIM5->CNT;
    for (uint32_t i = 0; i < N_TICKS; i++) {
        hal_wait_tick();
    }
    r_burst = TIM5->CNT - t0;
    r_overruns = hal_tick_overruns;
    r_cndtr = DMA1_Channel1->CNDTR;
    const uint32_t expect = N_TICKS * TICKS_PER_CONTROL;
    r_cadence_ok = (r_burst + 200u >= expect) && (r_burst <= expect + 200u)
                && (r_overruns == 0u) && (r_cndtr == 5u);
}

/* 2. Trigger position at one duty. */
static void test_position(unsigned k, float d)
{
    hal_write_duty(d);
    wait_us(200);                   /* two control periods: preload done */
    r_cmp3[k] = HRTIM1->sTimerxRegs[0].CMP3xR;
    r_dmin[k] = 0x7FFFFFFF;
    r_dmax[k] = -0x7FFFFFFF;
    r_n[k] = 0;
    for (unsigned i = 0; i < 16u; i++) {
        ADC1->ISR = ADC_ISR_EOS;
        if (!wait_isr(ADC_ISR_EOS)) {
            return;
        }
        ADC1->ISR = ADC_ISR_EOSMP;
        if (!wait_isr(ADC_ISR_EOSMP)) {
            return;
        }
        const int32_t cnt = (int32_t)HRTIM1->sTimerxRegs[0].CNTxR;
        const int32_t delta = cnt - (int32_t)r_cmp3[k];
        if (delta < r_dmin[k]) { r_dmin[k] = delta; }
        if (delta > r_dmax[k]) { r_dmax[k] = delta; }
        r_n[k]++;
    }
}

/* 3. VREFINT, single software conversions. Leaves ADC1 off the trigger. */
static void test_vrefint(void)
{
    ADC1->CR |= ADC_CR_ADSTP;
    while (ADC1->CR & ADC_CR_ADSTART) { }
    ADC1->CR |= ADC_CR_ADDIS;
    while (ADC1->CR & ADC_CR_ADEN) { }
    DMA1_Channel1->CCR &= ~DMA_CCR_EN;

    ADC12_COMMON->CCR |= ADC_CCR_VREFEN;
    wait_us(50);

    ADC1->CFGR &= ~(ADC_CFGR_EXTEN | ADC_CFGR_DMAEN | ADC_CFGR_DMACFG);
    ADC1->SQR1 = (18u << ADC_SQR1_SQ1_Pos);                 /* L = 0 */
    ADC1->SMPR2 |= (7UL << ADC_SMPR2_SMP18_Pos);            /* 640.5 cycles */

    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR |= ADC_CR_ADEN;
    while (!(ADC1->ISR & ADC_ISR_ADRDY)) { }

    uint32_t sum = 0;
    for (unsigned i = 0; i < 16u; i++) {
        ADC1->ISR = ADC_ISR_EOC;
        ADC1->CR |= ADC_CR_ADSTART;
        if (!wait_isr(ADC_ISR_EOC)) {
            return;
        }
        sum += ADC1->DR;
    }
    r_vref_raw = (sum + 8u) / 16u;
    r_vref_cal = *VREFINT_CAL_ADDR;
    r_vdda_mv = r_vref_raw ? (VREFINT_CAL_MV * r_vref_cal + r_vref_raw / 2u)
                             / r_vref_raw : 0u;
    r_vref_ok = (r_vdda_mv >= 3200u) && (r_vdda_mv <= 3400u);
}

static void line_pf(const char *name, bool ok)
{
    uart_puts("  ");
    uart_puts(name);
    uart_puts(ok ? "  PASS\r\n" : "  FAIL\r\n");
}

static void print_mv(const char *name, float v)
{
    uart_puts("    ");
    uart_puts(name);
    uart_puti((int32_t)(v * 1000.0f));
    uart_puts("\r\n");
}

static void print_all(void)
{
    unsigned fails = 0;
    uart_puts("\r\nbringup_adc: layer 2, no wiring\r\n");

    uart_puts("cadence: 1000 ticks in ");
    uart_putu(r_burst);
    uart_puts(" TIM5 ticks (expect 17000000), overruns ");
    uart_putu(r_overruns);
    uart_puts(", DMA count ");
    uart_putu(r_cndtr);
    uart_puts("\r\n");
    if (!r_cadence_ran) {
        uart_puts("  no end of sequence at all: trigger or ADC not running\r\n");
    }
    line_pf("cadence 10 kHz, no overrun, DMA complete", r_cadence_ok);
    fails += !r_cadence_ok;

    for (unsigned k = 0; k < 2u; k++) {
        uart_puts(k == 0u ? "position at 30 %: CMP3 " : "position at 50 %: CMP3 ");
        uart_putu(r_cmp3[k]);
        uart_puts(", counter past it ");
        uart_puti(r_n[k] ? r_dmin[k] : 0);
        uart_puts("..");
        uart_puti(r_n[k] ? r_dmax[k] : 0);
        uart_puts(" counts, n ");
        uart_putu(r_n[k]);
        uart_puts(" (expect about 2000..2600)\r\n");
    }
    line_pf("trigger at mid on-time, follows the duty", r_pos_ok);
    fails += !r_pos_ok;

    uart_puts("hal_read_all, floating inputs on the Nucleo, x1000:\r\n");
    print_mv("i_out mA ", r_meas.i_out);
    print_mv("i_pv  mA ", r_meas.i_pv);
    print_mv("v_pv  mV ", r_meas.v_pv);
    print_mv("v_bus mV ", r_meas.v_bus);
    print_mv("t_ind mC ", r_meas.t_ind);

    uart_puts("VREFINT: raw ");
    uart_putu(r_vref_raw);
    uart_puts(", factory cal ");
    uart_putu(r_vref_cal);
    uart_puts(" at 3000 mV, so VDDA = ");
    uart_putu(r_vdda_mv);
    uart_puts(" mV (expect about 3300)\r\n");
    line_pf("ADC converts and scales correctly", r_vref_ok);
    fails += !r_vref_ok;

    uart_puts(fails ? "RESULT: FAIL (" : "RESULT: PASS (");
    uart_putu(fails);
    uart_puts(" failed)\r\n");
}

int main(void)
{
    hal_init();
    uart_init();
    tim5_init();

    test_cadence();
    test_position(0u, 0.30f);
    test_position(1u, 0.50f);

    const int32_t spread0 = r_dmax[0] - r_dmin[0];
    const int32_t spread1 = r_dmax[1] - r_dmin[1];
    const int32_t shift = (r_dmin[1] + r_dmax[1]) / 2 - (r_dmin[0] + r_dmax[0]) / 2;
    r_pos_ok = (r_n[0] == 16u) && (r_n[1] == 16u)
            && (r_dmin[0] >= 1000) && (r_dmax[0] <= 4000)
            && (r_dmin[1] >= 1000) && (r_dmax[1] <= 4000)
            && (spread0 <= 1000) && (spread1 <= 1000)
            && (shift <= 700) && (shift >= -700)
            && (r_cmp3[0] == 8160u) && (r_cmp3[1] == 13600u);

    /* hal_wait_tick never returns if the trigger is dead, so it is only
     * called once the cadence test has seen the ADC convert. */
    if (r_cadence_ran) {
        hal_wait_tick();
        hal_read_all(&r_meas);
    }

    test_vrefint();

    for (;;) {
        print_all();
        wait_us(2000000u);
    }
}
