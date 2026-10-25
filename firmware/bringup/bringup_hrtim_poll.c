/**
 * @file bringup_hrtim_poll.c
 * @brief Check of HAL layer 3 (HRTIM) on the Nucleo-G474RE with no wiring.
 *
 * The input data register reflects the pin level even when the pin is
 * driven by an alternate function, so the core can watch its own PWM
 * outputs. A fully unrolled loop copies GPIOA->IDR into RAM as fast as the
 * bus allows; TIM5, free running at 170 MHz, timestamps the start and end
 * of the burst, which gives the sample interval in timer ticks. One tick is
 * 5.88 ns, the same as one dead-time step, so the expected dead time is 17
 * ticks and the switching period 1700.
 *
 * Resolution is one sample, a few ticks, against 5.88 ns for the loopback
 * capture in bringup_hrtim.c. That is coarse but sufficient for the question
 * that matters before the board: whether the dead time is about 100 ns or
 * eight times shorter, which is what a wrong DTPRSC would give.
 *
 * The check that matters most is the overlap count: any sample with both
 * outputs high is shoot-through on the board, whatever the timings say.
 *
 * Results on the ST-LINK virtual COM port (LPUART1, PA2/PA3, 115200 8N1),
 * repeated every two seconds.
 *
 * What this cannot prove: absolute frequency (HRTIM and TIM5 share one
 * clock), and the dead time at the gates, which adds the UCC27211
 * propagation mismatch and is measured on the board at the GATE_L windows.
 *
 * Nucleo only. Never linked into the board build.
 */
#include "hal.h"
#include "params.h"

#include "stm32g474xx.h"

#define EXP_PERIOD      1700u   /* 170 MHz / 100 kHz */
#define EXP_DT          17u     /* 100 ns / 5.88 ns */
#define N_SAMPLES       4096u
#define MAX_EDGES       64u

#define BIT_H           8u      /* PA8, CHA1, PWM_H */
#define BIT_L           9u      /* PA9, CHA2, PWM_L */

static uint16_t g_buf[N_SAMPLES];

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

/* Fixed point with one decimal, for ticks per sample. */
static void uart_put_x10(uint32_t v10)
{
    uart_putu(v10 / 10u);
    uart_putc('.');
    uart_putc((char)('0' + (v10 % 10u)));
}

/* ---- Timebase ------------------------------------------------------------ */

static void tim5_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM5EN;
    (void)RCC->APB1ENR1;
    TIM5->PSC = 0;              /* 170 MHz, 5.88 ns per tick */
    TIM5->ARR = 0xFFFFFFFFUL;
    TIM5->EGR = TIM_EGR_UG;
    TIM5->CR1 = TIM_CR1_CEN;
}

static void wait_us(uint32_t us)
{
    const uint32_t t0 = hal_micros();
    while ((hal_micros() - t0) < us) { }
}

/* ---- Sampling ------------------------------------------------------------ */

/* Returns the burst length in TIM5 ticks. Unrolled by 16 so that loop
 * overhead is a small, regular fraction of each sample. */
static uint32_t sample_burst(void)
{
    const volatile uint32_t *idr = &GPIOA->IDR;
    uint16_t *p = g_buf;
    const uint32_t t0 = TIM5->CNT;
    for (uint32_t i = 0; i < N_SAMPLES; i += 16u) {
        p[0]  = (uint16_t)*idr;  p[1]  = (uint16_t)*idr;
        p[2]  = (uint16_t)*idr;  p[3]  = (uint16_t)*idr;
        p[4]  = (uint16_t)*idr;  p[5]  = (uint16_t)*idr;
        p[6]  = (uint16_t)*idr;  p[7]  = (uint16_t)*idr;
        p[8]  = (uint16_t)*idr;  p[9]  = (uint16_t)*idr;
        p[10] = (uint16_t)*idr;  p[11] = (uint16_t)*idr;
        p[12] = (uint16_t)*idr;  p[13] = (uint16_t)*idr;
        p[14] = (uint16_t)*idr;  p[15] = (uint16_t)*idr;
        p += 16;
    }
    return TIM5->CNT - t0;
}

/* ---- Analysis ------------------------------------------------------------ */

typedef struct {
    uint32_t idx[MAX_EDGES];
    uint32_t n;
} edges_t;

typedef struct {
    uint32_t min;
    uint32_t max;
    uint32_t n;
} stat_t;

static void push(edges_t *e, uint32_t i)
{
    if (e->n < MAX_EDGES) {
        e->idx[e->n++] = i;
    }
}

static void stat_add(stat_t *s, uint32_t v)
{
    if (v < s->min) { s->min = v; }
    if (v > s->max) { s->max = v; }
    s->n++;
}

/* For each edge in `a`, the distance in samples to the first edge in `b`
 * strictly after it. */
static stat_t intervals(const edges_t *a, const edges_t *b)
{
    stat_t s = { 0xFFFFFFFFu, 0u, 0u };
    uint32_t j = 0;
    for (uint32_t i = 0; i < a->n; i++) {
        while (j < b->n && b->idx[j] <= a->idx[i]) {
            j++;
        }
        if (j == b->n) {
            break;
        }
        stat_add(&s, b->idx[j] - a->idx[i]);
    }
    return s;
}

static unsigned g_fail;

/* tps10: ticks per sample times ten. Pass if the expected value lies within
 * one sample of every measured interval. */
static void report(const char *name, stat_t s, uint32_t tps10, uint32_t expect)
{
    const uint32_t lo = s.n ? (s.min * tps10 + 5u) / 10u : 0u;
    const uint32_t hi = s.n ? (s.max * tps10 + 5u) / 10u : 0u;
    const uint32_t tol = (tps10 + 9u) / 10u + 1u;
    const bool ok = (s.n >= 2u) && (lo <= expect + tol) && (hi + tol >= expect);
    if (!ok) {
        g_fail++;
    }
    uart_puts("  ");
    uart_puts(name);
    uart_puts(" samples ");
    uart_putu(s.n ? s.min : 0u);
    uart_puts("..");
    uart_putu(s.max);
    uart_puts(" = ticks ");
    uart_putu(lo);
    uart_puts("..");
    uart_putu(hi);
    uart_puts(" expect ");
    uart_putu(expect);
    uart_puts(ok ? "  PASS\r\n" : "  FAIL\r\n");
}

static void run_duty(float d, uint32_t on_ticks)
{
    hal_write_duty(d);
    hal_pwm_enable();
    wait_us(100);               /* ten periods: preload has transferred */
    const uint32_t burst = sample_burst();
    hal_pwm_disable();

    /* Static: 1 kB of edge lists is more than the linker script promises
     * the stack. */
    static edges_t h_rise, h_fall, l_rise, l_fall;
    h_rise.n = 0; h_fall.n = 0; l_rise.n = 0; l_fall.n = 0;
    uint32_t overlap = 0;
    for (uint32_t i = 1; i < N_SAMPLES; i++) {
        const uint32_t h0 = (g_buf[i - 1] >> BIT_H) & 1u;
        const uint32_t h1 = (g_buf[i] >> BIT_H) & 1u;
        const uint32_t l0 = (g_buf[i - 1] >> BIT_L) & 1u;
        const uint32_t l1 = (g_buf[i] >> BIT_L) & 1u;
        if (h1 && l1)  { overlap++; }
        if (!h0 && h1) { push(&h_rise, i); }
        if (h0 && !h1) { push(&h_fall, i); }
        if (!l0 && l1) { push(&l_rise, i); }
        if (l0 && !l1) { push(&l_fall, i); }
    }

    const uint32_t tps10 = (burst * 10u + N_SAMPLES / 2u) / N_SAMPLES;

    uart_puts("duty ");
    uart_putu((uint32_t)(d * 100.0f + 0.5f));
    uart_puts(" %, ");
    uart_put_x10(tps10);
    uart_puts(" ticks per sample (");
    uart_putu((tps10 * 588u + 500u) / 1000u);
    uart_puts(" ns resolution)\r\n");

    report("period   ", intervals(&h_rise, &h_rise), tps10, EXP_PERIOD);
    report("high CHA1", intervals(&h_rise, &h_fall), tps10, on_ticks - EXP_DT);
    report("dt H->L  ", intervals(&h_fall, &l_rise), tps10, EXP_DT);
    report("dt L->H  ", intervals(&l_fall, &h_rise), tps10, EXP_DT);

    const bool ok = (overlap == 0u);
    if (!ok) {
        g_fail++;
    }
    uart_puts("  overlap (both high) samples ");
    uart_putu(overlap);
    uart_puts(ok ? "  PASS\r\n" : "  FAIL: SHOOT-THROUGH\r\n");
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

int main(void)
{
    hal_init();
    uart_init();
    tim5_init();

    for (;;) {
        g_fail = 0;
        uart_puts("\r\nbringup_hrtim_poll: layer 3, no wiring, ticks of 5.88 ns\r\n");

        run_duty(0.30f, 510u);
        run_duty(0.50f, 850u);

        wait_us(100);
        const bool low = pins_low();
        if (!low) {
            g_fail++;
        }
        uart_puts(low ? "  both pins low when disabled  PASS\r\n"
                      : "  both pins low when disabled  FAIL\r\n");

        uart_puts(g_fail ? "RESULT: FAIL (" : "RESULT: PASS (");
        uart_putu(g_fail);
        uart_puts(" failed)\r\n");

        wait_us(2000000u);
    }
}
