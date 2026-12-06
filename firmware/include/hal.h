/**
 * @file hal.h
 * @brief Interface between the control code and the hardware.
 *
 * Two implementations: hal_board.c for the STM32G474, and hal_hitl.c, which
 * exchanges frames with the Python plant model. Everything above this header
 * compiles unchanged against either, and the HITL measures the tracking
 * efficiency on the same code that runs on the board.
 */
#ifndef HAL_H
#define HAL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/**
 * @brief Bring up clocks and peripherals. Empty under HITL.
 *
 * Called from main(). SystemInit runs before .data is copied and would lose
 * any global written here (SystemCoreClock included).
 */
void hal_init(void);

/** One set of measurements, all from the same conversion sequence. */
typedef struct {
    float v_pv;    /**< Panel voltage [V] */
    float i_pv;    /**< Panel current [A] */
    float v_bus;   /**< Battery bus voltage [V] */
    float i_out;   /**< Inductor (output) current [A] */
    float t_ind;   /**< Inductor temperature [degC] */
} hal_meas_t;

/**
 * @brief Read all channels from the latest conversion.
 *
 * On the board the sequence is triggered by the HRTIM at the middle of the
 * on-time, where the inductor current equals its average. Anywhere else the
 * 2.55 A ripple adds up to ~9 % error to the current reading.
 */
void hal_read_all(hal_meas_t *m);

/** Apply a duty in [0, 1]. The caller has already applied the control
 *  limits. The HAL only enforces the timer's own limits. */
void hal_write_duty(float d);

void hal_pwm_enable(void);
void hal_pwm_disable(void);

/** Charge the bootstrap capacitor with a few low-side-only periods before
 *  the high side switches for the first time. */
void hal_precharge_bootstrap(void);

/**
 * @brief Block until the next control period.
 *
 * On the board this waits for the end of the ADC sequence. Under HITL it
 * waits for the next frame, which keeps the firmware and the model in lock
 * step with no wall clock. The HITL therefore says nothing about timing, and
 * the cycle budget is measured on the board.
 */
void hal_wait_tick(void);

/** Whether the hardware overcurrent trip (comparator into the HRTIM fault
 *  input, no software in the path) is asserted. */
bool hal_fault_active(void);

/** Clear the latched fault. The retry policy is in the supervisor. */
void hal_fault_clear(void);

/** Auxiliary supply good. */
bool hal_pgood(void);

/** Microseconds since start. Wraps every 71.6 min, hence only for short
 *  intervals. */
uint32_t hal_micros(void);

void hal_led_heartbeat(bool on);
void hal_led_fault(bool on);

/** Diagnostic output. Must not block the control path. */
void hal_log(const uint8_t *buf, size_t n);

#endif /* HAL_H */
