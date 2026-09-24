/**
 * @file hitl_protocol.h
 * @brief Frame format shared with the Python plant model.
 *
 * The two sides run in lock step: the model advances one step and sends
 * measurements, the firmware answers with a duty cycle, the model advances
 * again. No wall clock is involved anywhere, so line rate affects how long a
 * run takes and nothing else. A run at 115200 baud produces the same numbers
 * as one at 2 Mbaud, it just finishes later.
 *
 * Two consequences, stated so they are not discovered later. This says
 * nothing about whether the control law fits in its interrupt, which is
 * measured on the board with the cycle counter and nowhere else. And with no
 * wall clock, simulated seconds cost frames: the supervisor runs at 10 Hz
 * against a 100 us control period, so its intervals take a thousand frames
 * each, and the five second panel-absent hold takes fifty thousand. Any test
 * exercising the state machine has to be sized in those terms rather than in
 * seconds.
 *
 * Binary rather than text. Serialising floats through decimal introduces
 * rounding that looks exactly like a control error, and chasing one of those
 * costs more than the format ever saves.
 *
 * Both structures are packed and little endian, matching Cortex-M and x86.
 * The Python side declares the same layout; see src/hitl/protocol.py.
 */
#ifndef HITL_PROTOCOL_H
#define HITL_PROTOCOL_H

#include <stdint.h>

#define HITL_MAGIC_TO_MCU   0x5A5Au
#define HITL_MAGIC_FROM_MCU 0xA5A5u

/** Model to firmware: one set of plant measurements. */
typedef struct __attribute__((packed)) {
    uint16_t magic;
    uint16_t seq;     /**< Increments every frame; see below */
    float    v_pv;    /**< [V] */
    float    i_pv;    /**< [A] */
    float    v_bus;   /**< [V] */
    float    i_out;   /**< [A] */
    float    t_ind;   /**< [degC] */
    uint8_t  flags;   /**< See HITL_RX_FLAG_* below */
    uint16_t crc;
} hitl_rx_frame_t;

/** Firmware to model: the duty applied, plus enough state to debug with. */
typedef struct __attribute__((packed)) {
    uint16_t magic;
    uint16_t seq;     /**< Echoes the frame being answered */
    float    duty;
    /* The two inputs to control_step that the plant does not already know.
     * Without them the reference has to be inferred from the voltage the
     * plant settles at, which only works once the loop has authority: while
     * the duty sits on a limit the reference can move without the panel
     * following it, and the two readings diverge exactly when a run is most
     * in need of explaining. */
    float    v_ref;   /**< Panel voltage reference the loop was given [V] */
    float    i_limit; /**< Current limit after derating [A] */
    uint8_t  phase;   /**< supervisor_phase_t */
    uint16_t flags;   /**< See HITL_FLAG_* below */
    uint16_t isr_cycles; /**< Control step duration, saturating */
    uint16_t crc;
} hitl_tx_frame_t;

#define HITL_FLAG_CC_ACTIVE  (1u << 0)
#define HITL_FLAG_FAULT      (1u << 1)
#define HITL_FLAG_LATCHED    (1u << 2)
#define HITL_FLAG_AT_D_MIN   (1u << 3)
#define HITL_FLAG_AT_D_MAX   (1u << 4)
/* The inductor temperature reading is outside the plausibility band, so the
 * limit is held at nominal rather than derated. Without this on the wire a
 * broken sensor is invisible from the PC: the log shows a converter running
 * at full limit and nothing to say the thermal protection is not watching. */
#define HITL_FLAG_T_SENSOR_BAD  (1u << 5)
/* Whether the stage is switching at all. The duty on the wire is forced to
 * zero when it is not, and zero duty is not the same physical state as an
 * open stage: with both switches off there is no path for inductor current,
 * whereas zero duty means the low side conducts for the whole period. A
 * model told only the duty drives the inductor to hundreds of amps in
 * reverse during the frames before the supervisor starts. */
#define HITL_FLAG_PWM_ON        (1u << 6)

/** Supervisor asked the HAL to clear the latched hardware fault. The model
 *  treats this as level-triggered, exactly as the HRTIM fault input is:
 *  clearing while the condition persists simply re-latches. */
#define HITL_FLAG_FAULT_CLEAR   (1u << 7)

/** The tracker is walking a global sweep rather than perturbing about a
 *  point. On the wire because the two are not separable from outside: the
 *  reference moves in both cases, and averaging over frames that mix them
 *  reports the mean of a ramp as though it were a settled voltage. Case (c)
 *  produced 55.2 V that way, which is not a peak on any curve.
 *
 *  Inferring it from the step size instead -- one volt sweeping against a
 *  quarter perturbing -- would work today and is the same class of mistake
 *  as inferring the body diode from the sign of the current, which drove
 *  v_pv to 441 V. The firmware knows; it should say. */
#define HITL_FLAG_SWEEPING      (1u << 8)

/** Model to firmware: the hardware comparator has tripped and latched. */
#define HITL_RX_FLAG_FAULT      (1u << 0)

/**
 * @brief CRC-16/CCITT-FALSE over a byte range.
 *
 * Computed over every field before crc itself. Cheap, and it catches the
 * framing errors that otherwise present as implausible measurements.
 */
uint16_t hitl_crc16(const uint8_t *data, uint16_t len);

/* Hooks that only the HITL HAL defines. Declared weak here, in the one header
 * both sides include, so the compiler checks the definition in hal_hitl.c
 * against the call in main.c; a board build links without them and the
 * addresses compare equal to NULL. */

/** Sweep interval override in control ticks, or 0 for the compiled-in one. */
uint32_t hitl_sweep_interval_ticks(void) __attribute__((weak));

/** Annotate the next reply frame. Called before hal_write_duty. */
void hitl_set_status(uint8_t phase, uint16_t flags, uint16_t isr_cycles,
                     float v_ref, float i_limit) __attribute__((weak));

#endif /* HITL_PROTOCOL_H */
