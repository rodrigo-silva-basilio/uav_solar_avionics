/**
 * @file bringup_hrtim.c
 * @brief Loopback check of HAL layer 3 (HRTIM) on the Nucleo-G474RE.
 *
 * Measures what the HRTIM actually puts on the pins, with no oscilloscope:
 * a jumper feeds each output back into a 32-bit timer clocked at 170 MHz,
 * whose input captures timestamp the edges. One capture tick is 5.88 ns,
 * the same as one dead-time step, so the dead time should read 17 ticks
 * and the switching period 1700.
 *
 * Wiring (Arduino header names on the Nucleo):
 *   PA8 (D7, CHA1, PWM_H) -> PA0 (A0, TIM5_CH1)
 *   PA9 (D8, CHA2, PWM_L) -> PA1 (A1, TIM5_CH2)
 *
 * Results go to the ST-LINK virtual COM port (LPUART1, PA2/PA3, 115200 8N1)
 * and repeat every two seconds, so a terminal opened late still sees them.
 *
 * What this proves: the registers produce the intended period, duty and
 * dead time at the MCU pins, the preload path applies a new duty, disable
 * forces both pins low, and the bootstrap precharge switches the low side
 * only. What it cannot prove: absolute frequency (HRTIM and capture timer
 * share one clock, so a 1 % HSI error cancels), and the dead time at the
 * gates, which adds the UCC27211 propagation mismatch and is measured on the
 * board at the GATE_L windows.
 *
 * The expected values are written as literals from the guide, not derived
 * from the HAL constants, so that the check is independent of the code it
 * checks.
 *
 * Nucleo only. Never linked into the board build.
 */
#include "hal.h"
#include "params.h"

#include "stm32g474xx.h"

#define EXP_PERIOD      1700u   /* 170 MHz / 100 kHz */
#define EXP_DT          17u     /* 100 ns / 5.88 ns */
#define TOL             1u      /* capture quantisation */
#define SAMPLES         64u
#define TIMEOUT         2000000u

/* ---- Virtual COM port --------------------------------------------------- */

static void uart_init(void)
{
    RCC->APB1ENR2 |= RCC_APB1ENR2_LPUART1EN;
    (void)RCC->APB1ENR2;

    /* PA2 TX, PA3 RX, AF12. Kernel clock is PCLK1 at reset, 170 MHz. */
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

/* ---- Capture timer ------------------------------------------------------ */

enum { RISE = 0, FALL = 1, BOTH = 2 };

/* CCxS values: 1 = ICx on its own input, 2 = ICx on the other input. */
enum { DIRECT = 1u, CROSS = 2u };

static void cap_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM5EN;
    (void)RCC->APB1ENR1;

    /* PA0, PA1 as TIM5_CH1, TIM5_CH2 on AF2. */
    GPIOA->AFR[0] = (GPIOA->AFR[0] & ~((0xFUL << 0) | (0xFUL << 4)))
                  | (2UL << 0) | (2UL << 4);
    GPIOA->PUPDR &= ~((3UL << 0) | (3UL << 2));
    GPIOA->MODER = (GPIOA->MODER & ~((3UL << 0) | (3UL << 2)))
                 | (2UL << 0) | (2UL << 2);

    TIM5->PSC = 0;              /* 170 MHz, 5.88 ns per tick */
    TIM5->ARR = 0xFFFFFFFFUL;
    TIM5->EGR = TIM_EGR_UG;
    TIM5->CR1 = TIM_CR1_CEN;
}

static uint32_t pol_bits(int pol, uint32_t p, uint32_t np)
{
    if (pol == FALL) {
        return p;
    }
    if (pol == BOTH) {
        return p | np;
    }
    return 0u;
}

static void cap_cfg(uint32_t cc1s, int pol1, uint32_t cc2s, int pol2)
{
    TIM5->CCER = 0;             /* CCxS is writable only with CCxE clear */
    TIM5->CCMR1 = (cc1s << TIM_CCMR1_CC1S_Pos) | (cc2s << TIM_CCMR1_CC2S_Pos);
    TIM5->CCER = TIM_CCER_CC1E | TIM_CCER_CC2E
               | pol_bits(pol1, TIM_CCER_CC1P, TIM_CCER_CC1NP)
               | pol_bits(pol2, TIM_CCER_CC2P, TIM_CCER_CC2NP);
    TIM5->SR = 0;
}

static uint32_t flag_of(unsigned ch)
{
    return (ch == 1u) ? TIM_SR_CC1IF : TIM_SR_CC2IF;
}

static uint32_t ccr_of(unsigned ch)
{
    return (ch == 1u) ? TIM5->CCR1 : TIM5->CCR2;
}

static bool wait_flag(uint32_t f)
{
    for (uint32_t i = 0; i < TIMEOUT; i++) {
        if (TIM5->SR & f) {
            return true;
        }
    }
    return false;
}

typedef struct {
    uint32_t min;
    uint32_t max;
    uint32_t n;
} stat_t;

/* Interval from an edge on channel `first` to the next edge on `second`.
 * Reading a CCR clears its flag. A stale flag on `second` (an edge that
 * landed between clearing SR and the `first` edge) gives a negative
 * difference, which wraps to a huge value and is discarded. */
static stat_t measure(unsigned first, unsigned second)
{
    stat_t s = { 0xFFFFFFFFu, 0u, 0u };
    for (uint32_t k = 0; k < SAMPLES; k++) {
        TIM5->SR = 0;
        if (!wait_flag(flag_of(first))) {
            break;
        }
        const uint32_t a = ccr_of(first);
        if (!wait_flag(flag_of(second))) {
            break;
        }
        const uint32_t b = ccr_of(second);
        const uint32_t d = b - a;
        if (d == 0u || d > EXP_PERIOD + 50u) {
            continue;
        }
        if (d < s.min) { s.min = d; }
        if (d > s.max) { s.max = d; }
        s.n++;
    }
    return s;
}

static void wait_us(uint32_t us)
{
    const uint32_t t0 = hal_micros();
    while ((hal_micros() - t0) < us) { }
}

static unsigned g_fail;

static void report(const char *name, stat_t s, uint32_t expect)
{
    const bool ok = (s.n >= SAMPLES / 2u)
                 && (s.min + TOL >= expect)
                 && (s.max <= expect + TOL);
    if (!ok) {
        g_fail++;
    }
    uart_puts("  ");
    uart_puts(name);
    uart_puts(" min ");
    uart_putu(s.n ? s.min : 0u);
    uart_puts(" max ");
    uart_putu(s.max);
    uart_puts(" n ");
    uart_putu(s.n);
    uart_puts(" expect ");
    uart_putu(expect);
    uart_puts(ok ? "  PASS\r\n" : "  FAIL\r\n");
}

/* One duty point. High time of CHA1 is the compare minus the rising dead
 * time, since the dead time delays the rising edge of output 1. */
static void run_duty(float d, uint32_t on_ticks)
{
    hal_write_duty(d);
    hal_pwm_enable();
    wait_us(100);               /* ten periods: preload has transferred */

    uart_puts("duty ");
    uart_putu((uint32_t)(d * 100.0f + 0.5f));
    uart_puts(" %\r\n");

    cap_cfg(DIRECT, RISE, DIRECT, RISE);
    report("period   ", measure(1u, 1u), EXP_PERIOD);

    cap_cfg(DIRECT, RISE, CROSS, FALL);      /* IC2 on TI1, falling */
    report("high CHA1", measure(1u, 2u), on_ticks - EXP_DT);

    cap_cfg(DIRECT, FALL, DIRECT, RISE);
    report("dt H->L  ", measure(1u, 2u), EXP_DT);

    cap_cfg(DIRECT, RISE, DIRECT, FALL);
    report("dt L->H  ", measure(2u, 1u), EXP_DT);
}

static void check(const char *name, bool ok)
{
    if (!ok) {
        g_fail++;
    }
    uart_puts("  ");
    uart_puts(name);
    uart_puts(ok ? "  PASS\r\n" : "  FAIL\r\n");
}

static bool pins_low(void)
{
    for (uint32_t i = 0; i < 20000u; i++) {
        if (GPIOA->IDR & ((1UL << 0) | (1UL << 1))) {
            return false;
        }
    }
    return true;
}

int main(void)
{
    hal_init();
    uart_init();
    cap_init();

    for (;;) {
        g_fail = 0;
        uart_puts("\r\nbringup_hrtim: layer 3 loopback, ticks of 5.88 ns\r\n");

        run_duty(0.30f, 510u);
        run_duty(0.50f, 850u);

        uart_puts("disable / precharge\r\n");
        hal_pwm_disable();
        wait_us(100);
        check("both pins low when disabled", pins_low());

        cap_cfg(DIRECT, BOTH, DIRECT, BOTH);
        hal_precharge_bootstrap();
        const uint32_t sr = TIM5->SR;
        check("precharge: CHA1 silent", (sr & TIM_SR_CC1IF) == 0u);
        check("precharge: CHA2 switching", (sr & TIM_SR_CC2IF) != 0u);
        check("both pins low after precharge", pins_low());

        uart_puts(g_fail ? "RESULT: FAIL (" : "RESULT: PASS (");
        uart_putu(g_fail);
        uart_puts(" failed)\r\n");

        wait_us(2000000u);
    }
}
