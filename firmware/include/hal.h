/**
 * @file hal.h
 * @brief The boundary between the control code and whatever it is driving.
 *
 * Two implementations exist. hal_board.c drives the converter through the
 * STM32G474 peripherals; hal_hitl.c exchanges frames with the Python plant
 * model over a serial link. Everything above this header compiles unchanged
 * against either. If a module above the HAL ever needs to know which one is
 * linked, the boundary is in the wrong place.
 *
 * That constraint is not tidiness. The tracking efficiency figure is the
 * central deliverable of this work, and it can only be measured against a
 * plant whose conditions repeat exactly, which rules out measuring it
 * outdoors. Writing the control loop against hardware registers and
 * abstracting afterwards would mean rewriting it.
 */
#ifndef HAL_H
#define HAL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/**
 * @brief Prepare whatever lies below this header, before anything above it
 *        runs.
 *
 * Nothing above the HAL may assume the layer beneath it is ready when main()
 * starts. On the board that is clocks, GPIO and timers; under HITL there is
 * nothing to do and the body is empty, which is the honest answer rather
 * than an absent function.
 *
 * Called from main() rather than from the startup file. Placing it in
 * SystemInit would run it before the .data segment is copied, so any global
 * it writes, SystemCoreClock among them, would be overwritten straight
 * afterwards by the value from flash.
 */
void hal_init(void);

/** One coherent set of measurements, all from the same conversion. */
typedef struct {
    float v_pv;    /**< Panel voltage [V] */
    float i_pv;    /**< Panel current [A] */
    float v_bus;   /**< Battery bus voltage [V] */
    float i_out;   /**< Post-inductor current [A] */
    float t_ind;   /**< Inductor temperature [degC] */
} hal_meas_t;

/**
 * @brief Read every channel as of the same instant.
 *
 * One call rather than five accessors, because the control law divides and
 * compares these against each other and mixing instants would make those
 * results meaningless. On the board the conversion is triggered by the
 * switching timer at the midpoint of the on-time: the inductor ripple is
 * 2.55 A peak to peak and unfiltered, so sampling anywhere else puts roughly
 * 9 per cent of random error on every current reading.
 */
void hal_read_all(hal_meas_t *m);

/**
 * @brief Apply a duty cycle in [0, 1].
 *
 * Already clamped by the caller. The HAL does not second-guess the control
 * law, since the limits depend on live measurements and belong with the
 * logic that computes them.
 */
void hal_write_duty(float d);

void hal_pwm_enable(void);
void hal_pwm_disable(void);

/**
 * @brief Charge the bootstrap capacitor before the high side is first used.
 *
 * A few switching periods with only the low side on. The time constant is
 * tens of nanoseconds, so this is generous by orders of magnitude; it exists
 * because forgetting it entirely is the realistic failure, not because the
 * duration is delicate.
 */
void hal_precharge_bootstrap(void);

/**
 * @brief Block until the next control period.
 *
 * On the board this waits on a timer. Under HITL it waits for a frame to
 * arrive, which is what lets the model and the firmware advance in lock
 * step with no wall clock involved: the model takes a step, the firmware
 * answers, the model takes another. Serial line rate therefore has no
 * bearing on the results, only on how long a run takes.
 *
 * The cost is that HITL says nothing about timing. That is measured
 * separately on the board with the cycle counter, which is the only place
 * it could be measured honestly anyway.
 */
void hal_wait_tick(void);

/**
 * @brief Whether the hardware overcurrent trip has fired.
 *
 * A comparator against an internal reference cuts the PWM in under a
 * microsecond, with no software in the path. This only reports it.
 */
bool hal_fault_active(void);

/** Clear a latched fault. The retry policy lives in the supervisor. */
void hal_fault_clear(void);

/** Auxiliary supply good. */
bool hal_pgood(void);

/**
 * @brief Microseconds since start.
 *
 * Wraps every 71.6 minutes, which a flight of any length crosses several
 * times. Intended for measuring short intervals, chiefly the interrupt
 * budget, where a wrap cannot fall inside the measurement. Anything counting
 * seconds should count its own invocations at a known cadence instead, as
 * the supervisor does, rather than subtract two of these values.
 */
uint32_t hal_micros(void);

void hal_led_heartbeat(bool on);
void hal_led_fault(bool on);

/**
 * @brief Emit diagnostic bytes.
 *
 * Never blocks the control path: on the board this hands off to DMA. Under
 * HITL it shares the link with the frame protocol, so callers keep it to
 * whole records rather than interleaving partial writes.
 */
void hal_log(const uint8_t *buf, size_t n);

#endif /* HAL_H */
