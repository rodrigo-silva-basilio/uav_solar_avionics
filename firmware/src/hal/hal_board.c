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

void hal_write_duty(float d) { (void)d; }

void hal_pwm_enable(void) { }
void hal_pwm_disable(void) { }
void hal_precharge_bootstrap(void) { }
void hal_wait_tick(void) { }

bool hal_fault_active(void) { return false; }
void hal_fault_clear(void) { }
bool hal_pgood(void) { return false; }

uint32_t hal_micros(void) { return 0u; }

void hal_led_heartbeat(bool on) { (void)on; }
void hal_led_fault(bool on) { (void)on; }

void hal_log(const uint8_t *buf, size_t n) { (void)buf; (void)n; }
