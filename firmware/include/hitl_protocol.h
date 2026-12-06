/**
 * @file hitl_protocol.h
 * @brief Frame format shared with the Python plant model.
 *
 * Lock step: the model advances one control period and sends measurements,
 * the firmware answers with a duty, and so on. With no wall clock, the link
 * speed only changes how long a run takes. Simulated time costs
 * frames: at 100 us per frame, one second of supervisor time is 10 000
 * frames.
 *
 * Binary, packed, little endian (Cortex-M and x86 agree). The Python side is
 * src/hitl/protocol.py.
 */
#ifndef HITL_PROTOCOL_H
#define HITL_PROTOCOL_H

#include <stdint.h>

#define HITL_MAGIC_TO_MCU   0x5A5Au
#define HITL_MAGIC_FROM_MCU 0xA5A5u

/** Model to firmware: one set of plant measurements. */
typedef struct __attribute__((packed)) {
    uint16_t magic;
    uint16_t seq;     /**< Increments every frame */
    float    v_pv;    /**< [V] */
    float    i_pv;    /**< [A] */
    float    v_bus;   /**< [V] */
    float    i_out;   /**< [A] */
    float    t_ind;   /**< [degC] */
    uint8_t  flags;   /**< HITL_RX_FLAG_* */
    uint16_t crc;
} hitl_rx_frame_t;

/** Firmware to model: the duty, plus state for logging. */
typedef struct __attribute__((packed)) {
    uint16_t magic;
    uint16_t seq;     /**< Echoes the frame being answered */
    float    duty;
    float    v_ref;   /**< Reference given to the CV loop [V] */
    float    i_limit; /**< Current limit after derating [A] */
    uint8_t  phase;   /**< supervisor_phase_t */
    uint16_t flags;   /**< HITL_FLAG_* */
    uint16_t isr_cycles; /**< Control step duration, saturating (unused) */
    uint16_t crc;
} hitl_tx_frame_t;

#define HITL_FLAG_CC_ACTIVE     (1u << 0)
#define HITL_FLAG_FAULT         (1u << 1)
#define HITL_FLAG_LATCHED       (1u << 2)
#define HITL_FLAG_AT_D_MIN      (1u << 3)
#define HITL_FLAG_AT_D_MAX      (1u << 4)
/** NTC reading implausible, limit held at nominal instead of derated. */
#define HITL_FLAG_T_SENSOR_BAD  (1u << 5)
/** Stage switching. Needed separately from the duty: an open stage and zero
 *  duty (low side on all period) are different circuits. */
#define HITL_FLAG_PWM_ON        (1u << 6)
/** Supervisor asked for the fault latch to be cleared. Level-triggered, as
 *  on the HRTIM: clearing while the condition persists re-latches. */
#define HITL_FLAG_FAULT_CLEAR   (1u << 7)
/** Global sweep in progress. Frames from a sweep are kept out of the
 *  averages taken over normal tracking. */
#define HITL_FLAG_SWEEPING      (1u << 8)

/** Model to firmware: the modelled comparator has tripped and latched. */
#define HITL_RX_FLAG_FAULT      (1u << 0)

/** CRC-16/CCITT-FALSE over every field before crc. */
uint16_t hitl_crc16(const uint8_t *data, uint16_t len);

/* Defined only by hal_hitl.c. Declared weak: a board build links without
 * them and their addresses compare equal to NULL. */

/** Sweep interval override in control ticks, or 0 for the default. */
uint32_t hitl_sweep_interval_ticks(void) __attribute__((weak));

/** Fill in the status fields of the next reply. Called before
 *  hal_write_duty. */
void hitl_set_status(uint8_t phase, uint16_t flags, uint16_t isr_cycles,
                     float v_ref, float i_limit) __attribute__((weak));

#endif /* HITL_PROTOCOL_H */
