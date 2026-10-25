/**
 * @file hal_board.c
 * @brief The HAL against the STM32G474 peripherals.
 *
 * Started as stubs, written before any peripheral so that the cross build,
 * the linker script and the startup file were proven against the real
 * sources before a single register was touched: this file has no host test
 * and no output to diff, so outside the bench the compiler is the only
 * verification available.
 *
 * Filled in by layer, each layer compiling before the next is written:
 * clocks and GPIO, HRTIM, ADC, then COMP and DAC. The HRTIM comes before
 * the ADC because the ADC trigger is an HRTIM compare: an ADC layer written
 * first would have to run on a software trigger, which works, survives
 * review, and puts random ripple error on every current reading.
 *
 * One requirement carries over from HITL and must not be lost. The HRTIM
 * fault input latches, so hal_fault_clear() has to clear the flag for real,
 * by level and not by edge: clearing while the condition is still present
 * must latch again. Without that the retry policy that HITL exercises does
 * not exist on the board, and the converter latches on the first transient.
 */
#include "hal.h"
#include "params.h"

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

/* ---- Layer 3: HRTIM ------------------------------------------------------
 *
 * Timer A drives the half bridge: CHA1 on PA8 is PWM_H, CHA2 on PA9 is
 * PWM_L, both on AF13. Output 1 is set on the period event and reset on
 * compare 1. Output 2 is not given set and reset sources of its own: with
 * dead time enabled the HRTIM derives it as the complement of output 1, so
 * no software path can ever command both sides on at once.
 *
 * Clock. With CKPSC = 0 the counter runs at 170 MHz x 32 = 5.44 GHz, so one
 * count is 184 ps and 100 kHz is 54 400 counts, inside the 0xFFDF ceiling.
 * The often quoted MPER = 5440 is wrong for every prescaler: the prescalers
 * are powers of two and 5440 would need a 544 MHz clock.
 *
 * Dead time. DTPRSC = 3 is intended to make one dead-time step equal to one
 * period of the 170 MHz timer clock, 5.88 ns, so 100 ns is 17 steps. The
 * prescaler semantics are taken from the ST HAL encoding (0 = x8, 3 = x1)
 * and are exactly the kind of fact this file cannot verify by compiling:
 * a wrong prescaler gives 12.5 ns of dead time and destroys the bridge on
 * the first switching edge. It is therefore measured, never assumed: by
 * loopback capture on the Nucleo (bringup/bringup_hrtim.c), and on the
 * board against the Vgs of Q2 at the GATE_L windows before any power stage
 * voltage is applied.
 *
 * Preload. PER and CMP1 are preloaded and transfer on the counter roll-over,
 * so a duty written mid-period takes effect at the start of the next one
 * and a period can never see half of an update.
 *
 * Order matters. The DLL must be calibrated before the high-resolution
 * counter runs, and OUTxR is configured while the counter is stopped. The
 * pins are switched to the alternate function last, with both outputs
 * disabled, so they leave reset high impedance (held low by the driver
 * pull-downs R11 and R13 on the board) and go straight to the idle low
 * level, never through an undefined state.
 */
#define HRTIM_MUL       32ULL
#define HRTIM_PER       ((uint32_t)(((uint64_t)SYSCLK_HZ * HRTIM_MUL) \
                                    / (uint64_t)F_SW_HZ))
_Static_assert(HRTIM_PER == 54400u, "HRTIM period must be 54400 at 100 kHz");
_Static_assert(HRTIM_PER <= 0xFFDFu, "HRTIM period above the 0xFFDF ceiling");

/* RM0440: with CKPSC = 0 a compare value below 0x60 is not honoured. The
 * same margin is kept below the period. VERIFY against the reference
 * manual revision in use. */
#define HRTIM_CMP_MIN   0x60u
#define HRTIM_CMP_MAX   (HRTIM_PER - HRTIM_CMP_MIN)

#define HRTIM_DTPRSC    3u
#define HRTIM_DT_MAX    511u          /* DTR and DTF are 9-bit fields */

/* Five switching periods. The bootstrap time constant is tens of
 * nanoseconds, so this is generous by orders of magnitude, as hal.h says. */
#define PRECHARGE_US    50u

#define PWM_H_PIN       8u
#define PWM_L_PIN       9u
#define AF_HRTIM1       13UL

#define TIMA            (HRTIM1->sTimerxRegs[0])

static void hrtim_init(void)
{
    RCC->APB2ENR |= RCC_APB2ENR_HRTIM1EN;
    (void)RCC->APB2ENR;

    /* DLL calibration, then periodic recalibration to track temperature. */
    HRTIM1->sCommonRegs.DLLCR = HRTIM_DLLCR_CAL | HRTIM_DLLCR_CALEN;
    while (!(HRTIM1->sCommonRegs.ISR & HRTIM_ISR_DLLRDY)) { }

    /* Continuous mode, preload on, update on roll-over, CKPSC = 0. */
    TIMA.TIMxCR = HRTIM_TIMCR_CONT | HRTIM_TIMCR_PREEN | HRTIM_TIMCR_TRSTU;
    TIMA.PERxR = HRTIM_PER;
    TIMA.CMP1xR = HRTIM_CMP_MIN;

    /* Same dead time on both edges. Computed rather than written as 17 so
     * that a change of DEAD_TIME_S in params.h cannot leave this behind. */
    uint32_t dt = (uint32_t)(DEAD_TIME_S * (float)SYSCLK_HZ + 0.5f);
    if (dt > HRTIM_DT_MAX) {
        dt = HRTIM_DT_MAX;
    }
    TIMA.DTxR = (HRTIM_DTPRSC << HRTIM_DTR_DTPRSC_Pos)
              | (dt << HRTIM_DTR_DTR_Pos)
              | (dt << HRTIM_DTR_DTF_Pos);

    /* Dead time on, positive polarity, idle low. Fault state set to
     * inactive now, while the counter is stopped, so that layer 4 only has
     * to route the comparator to the fault input. */
    TIMA.OUTxR = HRTIM_OUTR_DTEN | HRTIM_OUTR_FAULT1_1 | HRTIM_OUTR_FAULT2_1;

    TIMA.SETx1R = HRTIM_SET1R_PER;
    TIMA.RSTx1R = HRTIM_RST1R_CMP1;

    /* Move the preloaded PER and CMP1 into the active registers before the
     * counter starts, then start it. Outputs stay disabled. */
    HRTIM1->sCommonRegs.CR2 = HRTIM_CR2_TASWU;
    HRTIM1->sMasterRegs.MCR |= HRTIM_MCR_TACEN;

    GPIOA->AFR[1] = (GPIOA->AFR[1]
                     & ~((0xFUL << ((PWM_H_PIN - 8u) * 4u))
                       | (0xFUL << ((PWM_L_PIN - 8u) * 4u))))
                  | (AF_HRTIM1 << ((PWM_H_PIN - 8u) * 4u))
                  | (AF_HRTIM1 << ((PWM_L_PIN - 8u) * 4u));
    GPIOA->OSPEEDR |= (3UL << (PWM_H_PIN * 2u)) | (3UL << (PWM_L_PIN * 2u));
    GPIOA->PUPDR &= ~((3UL << (PWM_H_PIN * 2u)) | (3UL << (PWM_L_PIN * 2u)));
    GPIOA->MODER = (GPIOA->MODER
                    & ~((3UL << (PWM_H_PIN * 2u)) | (3UL << (PWM_L_PIN * 2u))))
                 | (2UL << (PWM_H_PIN * 2u)) | (2UL << (PWM_L_PIN * 2u));
}

void hal_init(void)
{
    clock_init();
    gpio_init();
    timers_init();
    hrtim_init();
}

/* The caller clamps to the control limits. This clamp is only the hardware
 * one, and also maps a NaN to the minimum rather than to an undefined
 * conversion. */
void hal_write_duty(float d)
{
    const float c = d * (float)HRTIM_PER;
    uint32_t cmp;
    if (!(c > (float)HRTIM_CMP_MIN)) {
        cmp = HRTIM_CMP_MIN;
    } else if (c >= (float)HRTIM_CMP_MAX) {
        cmp = HRTIM_CMP_MAX;
    } else {
        cmp = (uint32_t)(c + 0.5f);
    }
    TIMA.CMP1xR = cmp;
}

void hal_pwm_enable(void)
{
    HRTIM1->sCommonRegs.OENR = HRTIM_OENR_TA1OEN | HRTIM_OENR_TA2OEN;
}

void hal_pwm_disable(void)
{
    HRTIM1->sCommonRegs.ODISR = HRTIM_ODISR_TA1ODIS | HRTIM_ODISR_TA2ODIS;
}

/* Low side only: CHA2 runs as the complement of the internal CHA1 waveform
 * while the CHA1 pin stays at its idle low level. */
void hal_precharge_bootstrap(void)
{
    HRTIM1->sCommonRegs.OENR = HRTIM_OENR_TA2OEN;
    const uint32_t t0 = hal_micros();
    while ((hal_micros() - t0) < PRECHARGE_US) { }
    HRTIM1->sCommonRegs.ODISR = HRTIM_ODISR_TA2ODIS;
}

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
