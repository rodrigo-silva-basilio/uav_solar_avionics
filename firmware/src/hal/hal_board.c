/**
 * @file hal_board.c
 * @brief The HAL against the STM32G474 peripherals.
 *
 * Stubs. Written before any peripheral so that the cross build, the linker
 * script and the startup file are proven against the real sources before a
 * single register is touched: this file has no test and no output to diff,
 * so the compiler is the only verification available until the board exists.
 *
 * Filled in by layer, each layer compiling before the next is written:
 * clocks and GPIO, ADC, HRTIM, then COMP and DAC.
 *
 * One requirement carries over from HITL and must not be lost. The HRTIM
 * fault input latches, so hal_fault_clear() has to clear the flag for real,
 * by level and not by edge: clearing while the condition is still present
 * must latch again. Without that the retry policy that HITL exercises does
 * not exist on the board, and the converter latches on the first transient.
 */
#include "hal.h"

#include "stm32g474xx.h"

void hal_read_all(hal_meas_t *m)
{
    m->v_pv = 0.0f;
    m->i_pv = 0.0f;
    m->v_bus = 0.0f;
    m->i_out = 0.0f;
    m->t_ind = 0.0f;
}

/* ---- Layer 1: clocks, GPIO, tick, micros -------------------------------
 *
 * HSI16 and not HSE: the crystal is DNP on the board, so the internal
 * oscillator is the only source. Its +-1% is enough for a 100 kHz switching
 * period, for the UART, and for the P&O period, none of which are absolute
 * frequency references.
 *
 * HSI16 / 4 * 85 / 2 = 170 MHz. Above 150 MHz the G4 requires boost mode in
 * PWR_CR5 and four flash wait states, and both must be set before the clock
 * is switched, not after: a core running at 170 MHz against a flash still
 * configured for 26 MHz does not fault, it fetches garbage.
 */
#define SYSCLK_HZ   170000000UL

static void clock_init(void)
{
    /* Flash latency first, while still on HSI16 at 16 MHz. */
    FLASH->ACR = (FLASH->ACR & ~FLASH_ACR_LATENCY)
               | FLASH_ACR_LATENCY_4WS
               | FLASH_ACR_PRFTEN | FLASH_ACR_ICEN | FLASH_ACR_DCEN;
    while ((FLASH->ACR & FLASH_ACR_LATENCY) != FLASH_ACR_LATENCY_4WS) { }

    /* Boost mode. Required above 150 MHz. */
    RCC->APB1ENR1 |= RCC_APB1ENR1_PWREN;
    (void)RCC->APB1ENR1;
    PWR->CR5 &= ~PWR_CR5_R1MODE;

    RCC->CR |= RCC_CR_HSION;
    while (!(RCC->CR & RCC_CR_HSIRDY)) { }

    RCC->CR &= ~RCC_CR_PLLON;
    while (RCC->CR & RCC_CR_PLLRDY) { }

    /* M = 4, N = 85, R = 2: 16 / 4 * 85 / 2 = 170 MHz. */
    RCC->PLLCFGR = RCC_PLLCFGR_PLLSRC_HSI
                 | (3UL << RCC_PLLCFGR_PLLM_Pos)     /* M = 4  */
                 | (85UL << RCC_PLLCFGR_PLLN_Pos)
                 | (0UL << RCC_PLLCFGR_PLLR_Pos)     /* R = 2  */
                 | RCC_PLLCFGR_PLLREN;

    RCC->CR |= RCC_CR_PLLON;
    while (!(RCC->CR & RCC_CR_PLLRDY)) { }

    /* RM0440 requires the jump to a system clock above 80 MHz to pass
     * through an intermediate step with the AHB prescaler at 2, held for at
     * least 1 us, to limit the current step on the regulator. ST's own
     * HAL_RCC_ClockConfig does the same. VERIFY AT BRING-UP against the
     * reference manual revision in use. */
    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_HPRE) | RCC_CFGR_HPRE_DIV2;
    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_SW) | RCC_CFGR_SW_PLL;
    while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) { }

    /* At 85 MHz HCLK a microsecond is 85 cycles; 200 iterations of a
     * volatile loop is several times that on any optimisation level. */
    for (volatile uint32_t i = 0; i < 200u; i++) { }
    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_HPRE) | RCC_CFGR_HPRE_DIV1;

    SystemCoreClock = SYSCLK_HZ;
}

/* Pin map, guia_placa_v5 H.3. Only the layer-1 pins are touched here; the
 * analogue inputs, the HRTIM outputs and the fault input belong to later
 * layers and are deliberately left alone.
 *
 * PA11 and PA12 are also USB_DM and USB_DP, and on the LQFP48 the SYSCFG
 * pin remap decides whether they appear on pins 11/12 or 9/10. The reset
 * default is taken here. VERIFY AT BRING-UP: if the heartbeat LED does not
 * light, this remap is the first thing to check, not the LED.
 */
#define LED_HB_PIN    11u
#define LED_FLT_PIN   12u
#define PGOOD_PIN     2u

static void gpio_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN | RCC_AHB2ENR_GPIOBEN;
    (void)RCC->AHB2ENR;

    /* LEDs: push-pull outputs, low speed. */
    GPIOA->MODER &= ~((3UL << (LED_HB_PIN * 2)) | (3UL << (LED_FLT_PIN * 2)));
    GPIOA->MODER |=  ((1UL << (LED_HB_PIN * 2)) | (1UL << (LED_FLT_PIN * 2)));
    GPIOA->BSRR = (1UL << (LED_HB_PIN + 16)) | (1UL << (LED_FLT_PIN + 16));

    /* PGOOD: input. No pull, because the auxiliary supply drives it both
     * ways and a pull would mask an open trace as a valid level. */
    GPIOB->MODER &= ~(3UL << (PGOOD_PIN * 2));
    GPIOB->PUPDR &= ~(3UL << (PGOOD_PIN * 2));
}

/* TIM6 paces the control loop, TIM2 counts microseconds.
 *
 * TIM6 free-runs and hal_wait_tick spins on its update flag: main() is a
 * superloop, not an ISR, so there is nothing for an interrupt to preempt.
 * If the control path ever moves into an interrupt this function changes and
 * nothing above it does.
 *
 * TIM2 is 32-bit at 1 MHz, so hal_micros wraps every 71.6 minutes as hal.h
 * documents. The DWT cycle counter would have been free, but at 170 MHz it
 * wraps in 25 seconds, which is not the contract this header states.
 *
 * APB1 runs at SYSCLK with no prescaler, so the timer clock is 170 MHz.
 */
#define TICK_US   100u

static void timers_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM6EN | RCC_APB1ENR1_TIM2EN;
    (void)RCC->APB1ENR1;

    TIM6->PSC = (SYSCLK_HZ / 1000000UL) - 1UL;   /* 1 MHz */
    TIM6->ARR = TICK_US - 1UL;
    TIM6->EGR = TIM_EGR_UG;
    TIM6->SR = 0;
    TIM6->CR1 = TIM_CR1_CEN;

    TIM2->PSC = (SYSCLK_HZ / 1000000UL) - 1UL;   /* 1 MHz */
    TIM2->ARR = 0xFFFFFFFFUL;
    TIM2->EGR = TIM_EGR_UG;
    TIM2->CR1 = TIM_CR1_CEN;
}

void hal_init(void)
{
    clock_init();
    gpio_init();
    timers_init();
}

void hal_write_duty(float d) { (void)d; }

void hal_pwm_enable(void) { }
void hal_pwm_disable(void) { }
void hal_precharge_bootstrap(void) { }
/* Control periods that overran. If the flag is already set on entry the
 * previous period took longer than TICK_US, and any further overruns in that
 * same period are lost, since the flag cannot count. Nonzero here means the
 * 10 kHz timing the margins assume is not being met; read it in the debugger
 * until hal_log exists. */
volatile uint32_t hal_tick_overruns;

void hal_wait_tick(void)
{
    if (TIM6->SR & TIM_SR_UIF) {
        hal_tick_overruns++;
    }
    while (!(TIM6->SR & TIM_SR_UIF)) { }
    TIM6->SR = (uint16_t)~TIM_SR_UIF;
}

bool hal_fault_active(void) { return false; }
void hal_fault_clear(void) { }
bool hal_pgood(void)
{
    return (GPIOB->IDR & (1UL << PGOOD_PIN)) != 0UL;
}

uint32_t hal_micros(void) { return TIM2->CNT; }

void hal_led_heartbeat(bool on)
{
    GPIOA->BSRR = on ? (1UL << LED_HB_PIN) : (1UL << (LED_HB_PIN + 16));
}
void hal_led_fault(bool on)
{
    GPIOA->BSRR = on ? (1UL << LED_FLT_PIN) : (1UL << (LED_FLT_PIN + 16));
}

void hal_log(const uint8_t *buf, size_t n) { (void)buf; (void)n; }
