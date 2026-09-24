/**
 * @file bench.c
 * @brief Cycle budget for control_step, measured on the part it will run on.
 *
 * The question is narrow and worth stating precisely: does one call to
 * control_step fit inside the 100 us control period at 170 MHz, and by how
 * much.
 *
 * What is measured
 *   control_step exactly as compiled for the converter, from
 *   firmware/src/control.c, with no reimplementation and no stubs. It calls
 *   nothing from the HAL, which is what makes an isolated measurement honest.
 *
 * What is not measured
 *   The ADC conversion, the write to the timer, interrupt entry and exit,
 *   and register save and restore. The real interrupt is longer than this
 *   number, and the decision rule in read_results.py accounts for that.
 *
 * Conditions, all of which change the answer
 *   170 MHz from HSI16 through the PLL, boost mode as RM0440 requires above
 *   150 MHz, flash at four wait states with prefetch and both caches on.
 *   That is the production configuration; measuring at 16 MHz would give a
 *   smaller number that means nothing.
 *
 * Three things here exist because of how the first version behaved, and they
 * are not incidental.
 *
 *   A two second pause before the clock is touched. The first version
 *   reached 170 MHz within microseconds of reset and stayed there, which
 *   left no window for a debugger to attach: recovering it needed connect
 *   under reset with SRST asserted, and until that was found the part looked
 *   bricked. A program that can only be reached by a recovery procedure is
 *   badly built, whatever the recovery procedure is.
 *
 *   A return to HSI16 once the measurement is stored. The cycle counts are
 *   taken at 170 MHz, which is the point, and by the time the clock drops
 *   they are already in RAM. Ending slow costs the result nothing and makes
 *   reconnecting ordinary.
 *
 *   A stage marker written before every wait loop. If the part hangs, the
 *   marker says which loop, rather than leaving a program counter to be
 *   interpreted.
 */
#include <stdint.h>

#include "control.h"
#include "hal.h"
#include "params.h"

/* ------------------------------------------------------------------ */
/* Registers, declared here so everything this program touches is
 * visible in one file rather than spread across vendor headers.      */
/* ------------------------------------------------------------------ */
#define REG(a) (*(volatile uint32_t *)(a))

#define RCC_BASE     0x40021000u
#define RCC_CR       REG(RCC_BASE + 0x00)
#define RCC_CFGR     REG(RCC_BASE + 0x08)
#define RCC_PLLCFGR  REG(RCC_BASE + 0x0C)
#define RCC_APB1ENR1 REG(RCC_BASE + 0x58)

#define PWR_BASE     0x40007000u
#define PWR_CR1      REG(PWR_BASE + 0x00)
#define PWR_SR2      REG(PWR_BASE + 0x14)
#define PWR_CR5      REG(PWR_BASE + 0x80)

#define FLASH_ACR    REG(0x40022000u)

#define DWT_CTRL     REG(0xE0001000u)
#define DWT_CYCCNT   REG(0xE0001004u)
#define DEMCR        REG(0xE000EDFCu)
#define SCB_CPACR    REG(0xE000ED88u)

/* ------------------------------------------------------------------ */
#define N_RUNS 64

volatile uint32_t g_stage;         /* last point reached; see STAGE_* */
volatile uint32_t g_magic;         /* 0xB0000000 once results valid   */
volatile uint32_t g_sysclk_hz;
volatile uint32_t g_cycles_min;
volatile uint32_t g_cycles_med;
volatile uint32_t g_cycles_max;
volatile uint32_t g_cycles_first;
volatile uint32_t g_overhead;
volatile uint32_t g_fpu_enabled;
volatile float    g_duty_sink;     /* keeps the call from being elided */
volatile uint32_t g_samples[N_RUNS];

#define STAGE_START     1u
#define STAGE_WAITED    2u
#define STAGE_VOS       3u
#define STAGE_FLASH     4u
#define STAGE_HSI       5u
#define STAGE_PLL       6u
#define STAGE_SWITCHED  7u
#define STAGE_MEASURED  8u
#define STAGE_SLOWED    9u

/* ------------------------------------------------------------------ */
static void spin(uint32_t n)
{
    for (volatile uint32_t i = 0; i < n; i++) { }
}

static void clock_up(void)
{
    RCC_APB1ENR1 |= (1u << 28);                     /* PWR clock */
    PWR_CR1 = (PWR_CR1 & ~(3u << 9)) | (1u << 9);   /* VOS range 1 */
    while (PWR_SR2 & (1u << 10)) { }                /* VOSF clear */
    PWR_CR5 &= ~(1u << 8);                          /* R1MODE, boost */
    g_stage = STAGE_VOS;

    FLASH_ACR = (1u << 8)      /* prefetch      */
              | (1u << 9)      /* I-cache       */
              | (1u << 10)     /* D-cache       */
              | 4u;            /* 4 wait states */
    while ((FLASH_ACR & 7u) != 4u) { }
    g_stage = STAGE_FLASH;

    /* HSI16 rather than the ST-LINK's MCO: the solder bridges that route it
     * vary between board revisions, and cycle counting does not care about
     * clock accuracy. Only the wait states depend on frequency. */
    RCC_CR |= (1u << 8);
    while (!(RCC_CR & (1u << 10))) { }
    g_stage = STAGE_HSI;

    /* 16 / 4 = 4 MHz in, x85 = 340 MHz VCO, /2 = 170 MHz out. Both stay
     * inside the ranges RM0440 permits. */
    RCC_PLLCFGR = (2u << 0)          /* PLLSRC = HSI16 */
                | ((4u - 1u) << 4)   /* PLLM = 4       */
                | (85u << 8)         /* PLLN = 85      */
                | (0u << 25)         /* PLLR = /2      */
                | (1u << 24);        /* PLLREN         */
    RCC_CR |= (1u << 24);
    while (!(RCC_CR & (1u << 25))) { }
    g_stage = STAGE_PLL;

    /* RM0440 is specific about the order above 150 MHz: AHB at /2 across the
     * switch, back to /1 only once the clock is running. */
    RCC_CFGR = (RCC_CFGR & ~(0xFu << 4)) | (0x8u << 4);
    RCC_CFGR = (RCC_CFGR & ~3u) | 3u;
    while (((RCC_CFGR >> 2) & 3u) != 3u) { }
    spin(1000);
    RCC_CFGR &= ~(0xFu << 4);

    g_sysclk_hz = 170000000u;
    g_stage = STAGE_SWITCHED;
}

static void clock_down(void)
{
    RCC_CFGR = (RCC_CFGR & ~3u) | 1u;               /* SW = HSI16 */
    while (((RCC_CFGR >> 2) & 3u) != 1u) { }
    RCC_CR &= ~(1u << 24);                          /* PLL off */
    FLASH_ACR = (FLASH_ACR & ~7u) | 0u;             /* latency back to 0 */
    g_stage = STAGE_SLOWED;
}

static uint32_t median_of(uint32_t *v, int n)
{
    for (int i = 1; i < n; i++) {
        uint32_t k = v[i];
        int j = i - 1;
        while (j >= 0 && v[j] > k) { v[j + 1] = v[j]; j--; }
        v[j + 1] = k;
    }
    return v[n / 2];
}

int main(void)
{
    g_stage = STAGE_START;

    /* DBGMCU clock. target/stm32g4x.cfg writes DBGMCU_CR on every reset to
     * keep debug alive in the low power modes, and that write fails if the
     * peripheral is unclocked. The failure does not present as anything to
     * do with debug configuration: OpenOCD loses the target and retries for
     * a minute with "jtag status contains invalid mode value", which reads
     * like a dead part. One line, and it was worth an evening. */
    RCC_APB1ENR1 |= (1u << 22);

    /* CP10 and CP11 full access. Without this a hard-float build faults on
     * the first VFP instruction, so reaching the results at all is part of
     * the evidence that the FPU is in use. */
    SCB_CPACR |= (0xFu << 20);
    __asm volatile ("dsb; isb");
    g_fpu_enabled = (SCB_CPACR >> 20) & 0xFu;

    /* About two seconds at the 16 MHz reset clock. This is the window a
     * debugger needs, and it costs nothing but patience. */
    spin(2000000u);
    g_stage = STAGE_WAITED;

    clock_up();

    DEMCR |= (1u << 24);        /* TRCENA */
    DWT_CYCCNT = 0;
    DWT_CTRL |= 1u;             /* CYCCNTENA */

    control_state_t s;
    control_init(&s);

    /* An operating point in the middle of the envelope. The path through
     * control_step depends on the values only through short branches: the
     * minimum selector, the two clamps, the two anti-windup caps and the
     * guard on the division by v_pv. None of them calls anything or loops,
     * so the spread between paths is a handful of cycles; the division, the
     * most expensive single operation, is on this path. */
    hal_meas_t m = {
        .v_pv = 48.4f, .i_pv = 5.86f,
        .v_bus = 24.0f, .i_out = 11.4f, .t_ind = 40.0f,
    };
    const float v_ref = 48.4f;
    const float i_limit = 14.0f;

    /* Cost of reading the counter twice, subtracted from every sample so the
     * result is the function and not the instrumentation. */
    uint32_t t0 = DWT_CYCCNT;
    uint32_t t1 = DWT_CYCCNT;
    g_overhead = t1 - t0;

    for (int i = 0; i < N_RUNS; i++) {
        t0 = DWT_CYCCNT;
        float d = control_step(&s, &m, v_ref, i_limit);
        t1 = DWT_CYCCNT;
        g_duty_sink = d;
        g_samples[i] = (t1 - t0) - g_overhead;
    }

    /* The first call runs with a cold instruction cache and is reported on
     * its own. For a budget the number that matters is the worst case: the
     * interrupt has to fit every period, not on average. */
    g_cycles_first = g_samples[0];

    uint32_t sorted[N_RUNS];
    uint32_t lo = 0xFFFFFFFFu, hi = 0;
    for (int i = 0; i < N_RUNS; i++) {
        sorted[i] = g_samples[i];
        if (g_samples[i] < lo) { lo = g_samples[i]; }
        if (g_samples[i] > hi) { hi = g_samples[i]; }
    }
    g_cycles_min = lo;
    g_cycles_max = hi;
    g_cycles_med = median_of(sorted, N_RUNS);
    g_stage = STAGE_MEASURED;

    g_magic = 0xB0000000u;

    clock_down();
    for (;;) { __asm volatile ("nop"); }
}

/* ------------------------------------------------------------------ */
/* Startup. Two entries are enough: nothing here enables an interrupt. */
/* ------------------------------------------------------------------ */
extern uint32_t _estack, _etext, _sdata, _edata, _sbss, _ebss;

void Reset_Handler(void)
{
    uint32_t *src = &_etext, *dst = &_sdata;
    while (dst < &_edata) { *dst++ = *src++; }
    for (dst = &_sbss; dst < &_ebss; ) { *dst++ = 0; }
    main();
    for (;;) { }
}

void Default_Handler(void) { for (;;) { } }

__attribute__((section(".isr_vector")))
const void *const g_vectors[] = {
    (const void *)&_estack,
    (const void *)Reset_Handler,
    (const void *)Default_Handler,   /* NMI        */
    (const void *)Default_Handler,   /* HardFault  */
    (const void *)Default_Handler,   /* MemManage  */
    (const void *)Default_Handler,   /* BusFault   */
    (const void *)Default_Handler,   /* UsageFault */
};
