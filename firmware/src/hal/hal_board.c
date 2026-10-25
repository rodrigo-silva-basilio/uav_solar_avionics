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
 * clocks and GPIO, HRTIM, ADC, then COMP and DAC (layer numbers 1, 3, 2,
 * 4 are historical). The HRTIM comes before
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

/* TIM2 counts microseconds.
 *
 * The control loop used to be paced by TIM6. It is now paced by the end of
 * the ADC sequence (layer 2), which the HRTIM triggers, so the samples the
 * control step uses are never older than the conversion itself. With TIM6
 * the phase between the two timers was arbitrary and the sample age could
 * reach a full control period on top of the transport delay the phase
 * margins were computed with.
 *
 * TIM2 is 32-bit at 1 MHz, so hal_micros wraps every 71.6 minutes as hal.h
 * documents. The DWT cycle counter would have been free, but at 170 MHz it
 * wraps in 25 seconds, which is not the contract this header states.
 *
 * APB1 runs at SYSCLK with no prescaler, so the timer clock is 170 MHz.
 */
static void timers_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM2EN;
    (void)RCC->APB1ENR1;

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

/* Fault input digital filter: 3 is fHRTIM with N = 8, about 47 ns. Enough
 * to reject a single-cycle glitch, short against the sub-microsecond trip
 * the protection design assumes. Tune on the bench if switching noise
 * trips it. */
#define HRTIM_FLT_FILTER 3u

/* Switching periods per control period. */
#define HRTIM_ADC_DIV   ((uint32_t)(CONTROL_PERIOD_S * F_SW_HZ + 0.5f))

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

    /* ADC trigger 1 on timer A compare 3, kept at half of compare 1 by
     * hal_write_duty: the midpoint of the on-time, where the inductor
     * current equals its average. Postscaled so that one switching period
     * in HRTIM_ADC_DIV starts a conversion, which makes the control rate
     * exactly F_SW_HZ / HRTIM_ADC_DIV. The counter runs whether or not the
     * outputs are enabled, so the control loop keeps its cadence with the
     * stage off. */
    TIMA.CMP3xR = HRTIM_CMP_MIN;
    HRTIM1->sCommonRegs.ADC1R = HRTIM_ADC1R_AD1TAC3;
    HRTIM1->sCommonRegs.ADCPS1 = (HRTIM_ADC_DIV - 1u) << HRTIM_ADCPS1_AD1PSC_Pos;

    /* Fault 4 from COMP1 (layer 4), active high, internal source, short
     * digital filter. Enabled for timer A before the counter starts. */
    HRTIM1->sCommonRegs.FLTINR1 = HRTIM_FLTINR1_FLT4E | HRTIM_FLTINR1_FLT4P
                                | HRTIM_FLTINR1_FLT4SRC_0
                                | (HRTIM_FLT_FILTER << HRTIM_FLTINR1_FLT4F_Pos);
    TIMA.FLTxR = HRTIM_FLTR_FLT4EN;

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

/* ---- Layer 4: overcurrent trip, COMP1 + DAC3 into HRTIM fault 4 --------
 *
 * COMP1 compares I_OUT_SNS on PA1 (COMP1_INP) against DAC3 channel 1, an
 * internal-only DAC, set to I_TRIP_V. Its output is routed inside the chip
 * to HRTIM fault input 4, which forces both outputs to their inactive fault
 * state within the filter delay, with no software in the path.
 *
 * The route was measured, after a false start worth recording (Nucleo-
 * G474RE, 25 October 2026). A first test inverted the comparator with its
 * polarity bit and reported FLT6; the HAL was switched to FLT6 and then
 * showed a fault at rest. FLT6 has an internal source that is active at
 * rest, and the polarity trick had never raised the comparator at all. The
 * clean measurement drives PA1 to 3.3 V, confirms COMP1 high, and sees FLT4
 * fire. bringup/bringup_trip.c now subtracts the inputs already active at
 * rest before attributing a flag to the comparator.
 *
 * INMSEL = 4 selecting DAC3_CH1 is from the manual. The bring-up drives PA1
 * to 3.3 V and to ground, which shows the threshold lies between the two
 * but not that it is 2.2 V: test 1.7 on the board, or the optional
 * low-threshold trip test, closes that.
 *
 * Latching and clearing. The HRTIM disables the outputs on a fault and they
 * stay disabled until software enables them again, which it cannot do while
 * the fault input is still active. hal_fault_active() reports the latched
 * flag OR the live comparator output, so a clear issued while the current is
 * still above the threshold is not mistaken for recovery: that is the "by
 * level, not by edge" requirement from HITL case (i).
 */
#define DAC3_HFSEL_ABOVE_160MHZ 2u
#define DAC3_MODE_INTERNAL      3u      /* on-chip only, buffer off */
#define COMP1_INM_DAC3_CH1      4u
#define COMP1_HYST_20MV         2u      /* 0.2 A at 0.1 V per amp */

static void trip_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_DAC3EN;
    RCC->APB2ENR |= RCC_APB2ENR_SYSCFGEN;
    (void)RCC->APB2ENR;

    uint32_t code = (uint32_t)(I_TRIP_V / ADC_VREF_V * ADC_COUNTS + 0.5f);
    if (code > 4095u) {
        code = 4095u;
    }
    DAC3->MCR = (DAC3_HFSEL_ABOVE_160MHZ << DAC_MCR_HFSEL_Pos)
              | (DAC3_MODE_INTERNAL << DAC_MCR_MODE1_Pos);
    DAC3->DHR12R1 = code;
    DAC3->CR = DAC_CR_EN1;
    while (!(DAC3->SR & DAC_SR_DAC1RDY)) { }

    COMP1->CSR = (COMP1_INM_DAC3_CH1 << COMP_CSR_INMSEL_Pos)
               | (COMP1_HYST_20MV << COMP_CSR_HYST_Pos)
               | COMP_CSR_EN;                       /* INPSEL 0 = PA1 */

    /* DAC settling and comparator start-up are a few microseconds. */
    const uint32_t t0 = hal_micros();
    while ((hal_micros() - t0) < 20u) { }
}

/* ---- Layer 2: ADC ---------------------------------------------------------
 *
 * All five sense inputs are on ADC1, in one regular sequence triggered by
 * HRTIM ADC trigger 1 and moved to RAM by DMA1 channel 1 in circular mode.
 *
 *   rank  pin    channel  signal      sampling
 *   1     PA1    IN2      I_OUT_SNS   12.5 cycles   first: closest to mid on-time
 *   2     PA2    IN3      I_PV_SNS    12.5
 *   3     PA3    IN4      V_PV_SNS    24.5
 *   4     PB0    IN15     V_BUS_SNS   24.5
 *   5     PB12   IN11     NTC_SNS     47.5
 *
 * Channel numbers from the G474 datasheet pin table. VERIFY on the board at
 * test 1.7, which applies a known level to each input in turn: the Nucleo
 * cannot check the mapping without external wiring.
 *
 * Clock: synchronous, HCLK / 4 = 42.5 MHz, under the 60 MHz limit, and
 * synchronous so that the trigger-to-sample latency is deterministic rather
 * than jittering by one asynchronous clock. The sequence takes 184 ADC
 * cycles, 4.3 us, so the first sample sits at the midpoint of the on-time
 * and the last lands 4 us later; the voltages and the temperature move far
 * too slowly for that to matter.
 *
 * The output current comes first because it is the one that carries the
 * 2.55 A ripple: the input current is smoothed by the bulk capacitors.
 *
 * Trigger selection EXTSEL = 21 is HRTIM_ADC_TRG1 in the RM0440 table for
 * ADC1/2. A wrong value does not fail loudly here: the ADC simply never
 * converts and hal_wait_tick never returns. bringup/bringup_adc.c checks the
 * cadence and the trigger position against the HRTIM counter.
 */
#define ADC_N_CH        5u
#define ADC_EXTSEL_HRTIM_TRG1   21u

enum { RK_I_OUT = 0, RK_I_PV, RK_V_PV, RK_V_BUS, RK_NTC };

static volatile uint16_t g_adc[ADC_N_CH];

#define SMP_12_5        2u
#define SMP_24_5        3u
#define SMP_47_5        4u

static void adc_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_ADC12EN;
    RCC->AHB1ENR |= RCC_AHB1ENR_DMA1EN | RCC_AHB1ENR_DMAMUX1EN;
    (void)RCC->AHB1ENR;

    /* Analogue mode on the five inputs. This is also the reset state, set
     * explicitly so that no later layer can leave one of them digital. */
    GPIOA->MODER |= (3UL << (1u * 2u)) | (3UL << (2u * 2u)) | (3UL << (3u * 2u));
    GPIOB->MODER |= (3UL << (0u * 2u)) | (3UL << (12u * 2u));

    /* Synchronous clock, HCLK / 4. Writable only with both ADCs disabled. */
    ADC12_COMMON->CCR = (ADC12_COMMON->CCR & ~ADC_CCR_CKMODE)
                      | (3UL << ADC_CCR_CKMODE_Pos);

    /* Out of deep power down, regulator on, 20 us start-up. */
    ADC1->CR &= ~ADC_CR_DEEPPWD;
    ADC1->CR |= ADC_CR_ADVREGEN;
    const uint32_t t0 = hal_micros();
    while ((hal_micros() - t0) < 25u) { }

    /* Single-ended calibration, with the ADC disabled. */
    ADC1->CR &= ~ADC_CR_ADCALDIF;
    ADC1->CR |= ADC_CR_ADCAL;
    while (ADC1->CR & ADC_CR_ADCAL) { }
    for (volatile uint32_t i = 0; i < 64u; i++) { }   /* >4 ADC clocks */

    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR |= ADC_CR_ADEN;
    while (!(ADC1->ISR & ADC_ISR_ADRDY)) { }

    ADC1->SMPR1 = (SMP_12_5 << ADC_SMPR1_SMP2_Pos)
                | (SMP_12_5 << ADC_SMPR1_SMP3_Pos)
                | (SMP_24_5 << ADC_SMPR1_SMP4_Pos);
    ADC1->SMPR2 = (SMP_47_5 << ADC_SMPR2_SMP11_Pos)
                | (SMP_24_5 << ADC_SMPR2_SMP15_Pos);

    ADC1->SQR1 = ((ADC_N_CH - 1u) << ADC_SQR1_L_Pos)
               | (2u  << ADC_SQR1_SQ1_Pos)
               | (3u  << ADC_SQR1_SQ2_Pos)
               | (4u  << ADC_SQR1_SQ3_Pos)
               | (15u << ADC_SQR1_SQ4_Pos);
    ADC1->SQR2 = (11u << ADC_SQR2_SQ5_Pos);

    /* DMA before the ADC is started, or the first sequence is lost. */
    DMAMUX1_Channel0->CCR = 5u << DMAMUX_CxCR_DMAREQ_ID_Pos;    /* ADC1 */
    DMA1_Channel1->CCR = 0;
    DMA1_Channel1->CPAR = (uint32_t)&ADC1->DR;
    DMA1_Channel1->CMAR = (uint32_t)g_adc;
    DMA1_Channel1->CNDTR = ADC_N_CH;
    DMA1_Channel1->CCR = DMA_CCR_MINC | DMA_CCR_CIRC
                       | DMA_CCR_PSIZE_0 | DMA_CCR_MSIZE_0 | DMA_CCR_EN;

    /* 12 bit, right aligned, rising edge of HRTIM trigger 1, circular DMA,
     * and overwrite on overrun so that a late read costs a stale sample
     * rather than stopping the converter. */
    ADC1->CFGR = ADC_CFGR_DMAEN | ADC_CFGR_DMACFG | ADC_CFGR_OVRMOD
               | ADC_CFGR_EXTEN_0
               | (ADC_EXTSEL_HRTIM_TRG1 << ADC_CFGR_EXTSEL_Pos);

    ADC1->ISR = ADC_ISR_EOS | ADC_ISR_EOC | ADC_ISR_OVR;
    ADC1->CR |= ADC_CR_ADSTART;     /* armed; converts on each trigger */
}

/* Natural logarithm without libm, which the board build does not link.
 * x = m * 2^e with m in [1, 2); ln m = 2 atanh(s), s = (m - 1)/(m + 1) in
 * [0, 1/3]. Five terms leave an error below 4e-7, against 1e-4 needed for
 * 0.01 K on the NTC. */
static float ln_f(float x)
{
    union { float f; uint32_t u; } v = { .f = x };
    const int32_t e = (int32_t)((v.u >> 23) & 0xFFu) - 127;
    v.u = (v.u & 0x007FFFFFu) | 0x3F800000u;
    const float s = (v.f - 1.0f) / (v.f + 1.0f);
    const float s2 = s * s;
    const float series = s * (1.0f + s2 * (1.0f / 3.0f + s2 * (1.0f / 5.0f
                       + s2 * (1.0f / 7.0f + s2 * (1.0f / 9.0f)))));
    return (float)e * 0.69314718f + 2.0f * series;
}

/* NTC as the lower leg under NTC_R_TOP_OHM to 3V3_A. Beta model. A reading
 * at either rail cannot be a temperature, so it is mapped well outside the
 * sensor band in params.h and the supervisor flags the sensor instead of
 * acting on it: a short as hot, an open trace as cold, as params.h expects. */
static float ntc_temp_c(uint16_t counts)
{
    if (counts < 2u) {
        return 300.0f;
    }
    if (counts > 4093u) {
        return -100.0f;
    }
    const float c = (float)counts;
    const float r = NTC_R_TOP_OHM * c / (ADC_COUNTS - c);
    const float inv_t = (1.0f / 298.15f) + ln_f(r / NTC_R25_OHM) / NTC_BETA_K;
    return (1.0f / inv_t) - 273.15f;
}

/* Called once per control period, straight after hal_wait_tick, so the DMA
 * finished writing this set at least the call overhead ago and the next set
 * is one full control period away: the copy is coherent without a lock.
 *
 * Offsets and gains from the calibration of test 1.7 belong here, between
 * the counts and the scale factors. Until then the nominal scales apply. */
void hal_read_all(hal_meas_t *m)
{
    m->i_out = (float)g_adc[RK_I_OUT] * ADC_LSB_V * I_OUT_SCALE;
    m->i_pv  = (float)g_adc[RK_I_PV]  * ADC_LSB_V * I_PV_SCALE;
    m->v_pv  = (float)g_adc[RK_V_PV]  * ADC_LSB_V * V_PV_SCALE;
    m->v_bus = (float)g_adc[RK_V_BUS] * ADC_LSB_V * V_BUS_SCALE;
    m->t_ind = ntc_temp_c(g_adc[RK_NTC]);
}

void hal_init(void)
{
    clock_init();
    gpio_init();
    timers_init();
    trip_init();        /* comparator settled before the fault is armed */
    hrtim_init();
    adc_init();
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
    uint32_t mid = cmp / 2u;
    if (mid < HRTIM_CMP_MIN) {
        mid = HRTIM_CMP_MIN;
    }
    /* Both preloaded, both transfer on the same roll-over: the trigger can
     * never sit at the midpoint of a duty that is not the one applied. */
    TIMA.CMP1xR = cmp;
    TIMA.CMP3xR = mid;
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
 * previous period took longer than one control period, and any further overruns in that
 * same period are lost, since the flag cannot count. Nonzero here means the
 * 10 kHz timing the margins assume is not being met; read it in the debugger
 * until hal_log exists. */
volatile uint32_t hal_tick_overruns;

void hal_wait_tick(void)
{
    if (ADC1->ISR & ADC_ISR_EOS) {
        hal_tick_overruns++;
    }
    while (!(ADC1->ISR & ADC_ISR_EOS)) { }
    ADC1->ISR = ADC_ISR_EOS;            /* write 1 to clear */
    /* EOS is raised at the end of the last conversion; the DMA moves that
     * result a few cycles later. In circular mode the count reloads to the
     * sequence length after the last transfer, which is the signal that
     * the whole set is in RAM. */
    while (DMA1_Channel1->CNDTR != ADC_N_CH) { }
}

bool hal_fault_active(void)
{
    return ((HRTIM1->sCommonRegs.ISR & HRTIM_ISR_FLT4) != 0u)
        || ((COMP1->CSR & COMP_CSR_VALUE) != 0u);
}

void hal_fault_clear(void)
{
    HRTIM1->sCommonRegs.ICR = HRTIM_ICR_FLT4C;
}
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
