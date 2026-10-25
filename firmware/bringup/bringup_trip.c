/**
 * @file bringup_trip.c
 * @brief Check of HAL layer 4 (COMP1 + DAC3 into HRTIM fault) on the
 *        Nucleo-G474RE, with no wiring.
 *
 * PA1 carries no signal on the Nucleo and sits near ground, below the 2.2 V
 * threshold, so the comparator output is low. To fire the trip the test
 * drives PA1 itself as a push-pull output at 3.3 V, above the threshold,
 * which is an overcurrent as far as the comparator can tell, then returns
 * it to analogue mode. An earlier version inverted the comparator with its
 * polarity bit instead. The comparator never went high that way, and the
 * FLT6 flag it reported came from a fault input whose internal source is
 * active at rest.
 *
 * Checked:
 *  1. At rest the comparator is low, no fault, and the PWM switches.
 *  2. Which HRTIM fault input COMP1 reaches. All six are enabled with the
 *     internal source for this test only, and the inputs already active at
 *     rest are recorded first and excluded, so only a flag the comparator
 *     raised is attributed to it. The HAL arms FLT4 alone.
 *  3. A forced trip stops both outputs, and hal_pwm_enable cannot restart
 *     them while it is active.
 *  4. Clearing while the comparator is still high leaves hal_fault_active
 *     true: the level requirement from HITL case (i).
 *  5. With the comparator low again, a clear and an enable restore
 *     switching.
 *
 * Not checked: that INMSEL selects DAC3_CH1 and the threshold sits at
 * 2.2 V, which needs a known level on PA1 (board test 1.7, or the optional
 * low-threshold trip). Nor the trip delay, which needs a probe.
 *
 * Results on the ST-LINK virtual COM port (LPUART1, 115200 8N1), printed
 * every two seconds after the single run.
 *
 * Nucleo only. Never linked into the board build.
 */
#include "hal.h"
#include "params.h"

#include "stm32g474xx.h"

#define BIT_H   8u
#define BIT_L   9u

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

/* ---- Helpers ------------------------------------------------------------- */

static void wait_us(uint32_t us)
{
    const uint32_t t0 = hal_micros();
    while ((hal_micros() - t0) < us) { }
}

/* Transitions of PA8 over a short burst of reads, about 4 periods. */
static uint32_t pwm_edges(void)
{
    uint32_t n = 0;
    uint32_t prev = GPIOA->IDR & (1UL << BIT_H);
    for (uint32_t i = 0; i < 2000u; i++) {
        const uint32_t now = GPIOA->IDR & (1UL << BIT_H);
        if (now != prev) {
            n++;
        }
        prev = now;
    }
    return n;
}

static bool pins_low(void)
{
    for (uint32_t i = 0; i < 20000u; i++) {
        if (GPIOA->IDR & ((1UL << BIT_H) | (1UL << BIT_L))) {
            return false;
        }
    }
    return true;
}

static bool comp_high(void)
{
    return (COMP1->CSR & COMP_CSR_VALUE) != 0u;
}

/* PA1 as a push-pull output at 3.3 V (overcurrent), or back to analogue. */
static void force_comp(bool high)
{
    if (high) {
        GPIOA->BSRR = 1UL << 1;
        GPIOA->MODER = (GPIOA->MODER & ~(3UL << 2)) | (1UL << 2);
    } else {
        GPIOA->BSRR = 1UL << (1 + 16);
        wait_us(5);                 /* discharge the pin while driven low */
        GPIOA->MODER |= (3UL << 2);
    }
    wait_us(10);
}

#define ALL_FLT_ISR (HRTIM_ISR_FLT1 | HRTIM_ISR_FLT2 | HRTIM_ISR_FLT3 \
                   | HRTIM_ISR_FLT4 | HRTIM_ISR_FLT5 | HRTIM_ISR_FLT6)
#define ALL_FLT_ICR (HRTIM_ICR_FLT1C | HRTIM_ICR_FLT2C | HRTIM_ICR_FLT3C \
                   | HRTIM_ICR_FLT4C | HRTIM_ICR_FLT5C | HRTIM_ICR_FLT6C)

static uint32_t flt_number_list(uint32_t isr, char *out)
{
    static const uint32_t bit[6] = { HRTIM_ISR_FLT1, HRTIM_ISR_FLT2,
                                     HRTIM_ISR_FLT3, HRTIM_ISR_FLT4,
                                     HRTIM_ISR_FLT5, HRTIM_ISR_FLT6 };
    uint32_t n = 0;
    for (unsigned k = 0; k < 6u; k++) {
        if (isr & bit[k]) {
            out[n++] = (char)('1' + k);
            out[n++] = ' ';
        }
    }
    out[n] = '\0';
    return n;
}

/* ---- Results ------------------------------------------------------------- */

static bool     r_rest_comp_low, r_rest_no_fault, r_forced_comp_high;
static uint32_t r_rest_edges;
static uint32_t r_flt_isr, r_flt_rest;
static bool     r_tripped_low, r_enable_refused;
static uint32_t r_oenr_after_trip;
static bool     r_level_holds;
static bool     r_recovered_clear;
static uint32_t r_recovered_edges;

static void run(void)
{
    /* 1. Rest. */
    hal_write_duty(0.30f);
    hal_pwm_enable();
    wait_us(100);
    r_rest_comp_low = !comp_high();
    r_rest_no_fault = !hal_fault_active();
    r_rest_edges = pwm_edges();

    /* 2. Which fault input. All six on, internal source, active high. The
     * HAL already armed FLT4 with a filter, which is kept. */
    const uint32_t cfg = HRTIM_FLTINR1_FLT1E | HRTIM_FLTINR1_FLT1P
                       | HRTIM_FLTINR1_FLT1SRC_0;
    HRTIM1->sCommonRegs.FLTINR1 |= cfg | (cfg << 8) | (cfg << 16) | (cfg << 24);
    HRTIM1->sCommonRegs.FLTINR2 |= cfg | (cfg << 8);
    HRTIM1->sCommonRegs.ICR = ALL_FLT_ICR;
    wait_us(10);
    r_flt_rest = HRTIM1->sCommonRegs.ISR & ALL_FLT_ISR;
    HRTIM1->sCommonRegs.ICR = ALL_FLT_ICR;

    force_comp(true);
    r_forced_comp_high = comp_high();
    r_flt_isr = HRTIM1->sCommonRegs.ISR & ALL_FLT_ISR & ~r_flt_rest;

    /* 3. Outputs stopped, and cannot be restarted while active. */
    r_oenr_after_trip = HRTIM1->sCommonRegs.OENR
                      & (HRTIM_OENR_TA1OEN | HRTIM_OENR_TA2OEN);
    r_tripped_low = pins_low();
    hal_pwm_enable();
    wait_us(50);
    r_enable_refused = pins_low();

    /* 4. Clear while still active. */
    hal_fault_clear();
    wait_us(10);
    r_level_holds = hal_fault_active();

    /* 5. Condition gone: clear, enable, switching again. */
    force_comp(false);
    HRTIM1->sCommonRegs.ICR = ALL_FLT_ICR;
    hal_fault_clear();
    wait_us(10);
    r_recovered_clear = !hal_fault_active();
    hal_pwm_enable();
    wait_us(100);
    r_recovered_edges = pwm_edges();
    hal_pwm_disable();
}

static unsigned g_fail;

static void line_pf(const char *name, bool ok)
{
    if (!ok) {
        g_fail++;
    }
    uart_puts("  ");
    uart_puts(name);
    uart_puts(ok ? "  PASS\r\n" : "  FAIL\r\n");
}

static void print_all(void)
{
    char list[16];
    g_fail = 0;
    uart_puts("\r\nbringup_trip: layer 4, no wiring\r\n");

    line_pf("rest: comparator low", r_rest_comp_low);
    line_pf("rest: no fault", r_rest_no_fault);
    uart_puts("  rest: PA8 edges in burst ");
    uart_putu(r_rest_edges);
    uart_puts("\r\n");
    line_pf("rest: PWM switching", r_rest_edges >= 2u);

    flt_number_list(r_flt_rest, list);
    uart_puts("  fault inputs already active at rest (excluded): ");
    uart_puts(list[0] ? list : "none");
    uart_puts("\r\n");
    flt_number_list(r_flt_isr, list);
    uart_puts("  COMP1 reaches HRTIM fault input(s): ");
    uart_puts(list[0] ? list : "none");
    uart_puts("(HAL arms 4)\r\n");
    line_pf("PA1 at 3.3 V: comparator high", r_forced_comp_high);
    line_pf("route COMP1 -> FLT4", r_flt_isr == HRTIM_ISR_FLT4);

    uart_puts("  OENR after trip ");
    uart_putu(r_oenr_after_trip);
    uart_puts(" (expect 0)\r\n");
    line_pf("trip: both outputs low", r_tripped_low && r_oenr_after_trip == 0u);
    line_pf("trip: enable refused while active", r_enable_refused);
    line_pf("clear while active: fault still reported", r_level_holds);
    line_pf("recovery: fault cleared", r_recovered_clear);
    uart_puts("  recovery: PA8 edges in burst ");
    uart_putu(r_recovered_edges);
    uart_puts("\r\n");
    line_pf("recovery: PWM switching again", r_recovered_edges >= 2u);

    uart_puts(g_fail ? "RESULT: FAIL (" : "RESULT: PASS (");
    uart_putu(g_fail);
    uart_puts(" failed)\r\n");
}

int main(void)
{
    hal_init();
    uart_init();
    run();
    for (;;) {
        print_all();
        wait_us(2000000u);
    }
}
