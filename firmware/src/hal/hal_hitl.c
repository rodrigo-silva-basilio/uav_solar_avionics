/**
 * @file hal_hitl.c
 * @brief HAL implementation that talks to the Python plant model.
 *
 * Runs as an ordinary process on the host, exchanging frames over stdin and
 * stdout. Not a serial port: the model launches this as a subprocess, which
 * removes a cable and a baud rate from the list of things that can go wrong
 * while changing nothing about the protocol. Moving to a real link later
 * means replacing the two read and write calls below.
 *
 * hal_wait_tick blocks until a frame arrives, which is what puts the two
 * sides in lock step. Nothing here consults a clock.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "hal.h"
#include "hitl_protocol.h"

static hitl_rx_frame_t g_rx;
static hitl_tx_frame_t g_tx;
static bool g_have_frame;
static bool g_pwm_enabled;
static uint16_t g_expected_seq;
static bool g_seq_known;

uint16_t hitl_crc16(const uint8_t *data, uint16_t len)
{
    uint16_t crc = 0xFFFFu;
    for (uint16_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int bit = 0; bit < 8; bit++) {
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u)
                                  : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

/* Reads block until the whole frame is present. A short read is normal on a
 * pipe and means the writer has not finished, not that anything is wrong. */
static bool read_exact(void *dst, size_t n)
{
    uint8_t *p = dst;
    size_t got = 0;
    while (got < n) {
        ssize_t r = read(STDIN_FILENO, p + got, n - got);
        if (r <= 0) {
            return false;   /* model closed the pipe: the run is over */
        }
        got += (size_t)r;
    }
    return true;
}

static bool write_exact(const void *src, size_t n)
{
    const uint8_t *p = src;
    size_t sent = 0;
    while (sent < n) {
        ssize_t w = write(STDOUT_FILENO, p + sent, n - sent);
        if (w <= 0) {
            return false;
        }
        sent += (size_t)w;
    }
    return true;
}

/* Resynchronise by discarding bytes until the magic word appears. A run that
 * starts mid-frame would otherwise interpret arbitrary bytes as measurements,
 * which looks like a plant behaving impossibly rather than like a framing
 * error, and that is an expensive thing to debug. */
/* Distinguishes a closed pipe from a rejected frame: the caller cannot tell
 * them apart from a boolean, and stdio's feof says nothing here because these
 * reads go through the file descriptor rather than through stdin. Mixing the
 * two is what made an earlier version spin forever at end of input. */
typedef enum { FRAME_OK, FRAME_BAD, FRAME_EOF } frame_result_t;

static frame_result_t find_frame(void)
{
    uint8_t byte;
    uint16_t magic = 0;

    for (;;) {
        if (!read_exact(&byte, 1)) {
            return FRAME_EOF;
        }
        magic = (uint16_t)((magic >> 8) | ((uint16_t)byte << 8));
        if (magic == HITL_MAGIC_TO_MCU) {
            break;
        }
    }

    g_rx.magic = HITL_MAGIC_TO_MCU;
    if (!read_exact((uint8_t *)&g_rx + sizeof(g_rx.magic),
                    sizeof(g_rx) - sizeof(g_rx.magic))) {
        return FRAME_EOF;
    }

    uint16_t want = hitl_crc16((const uint8_t *)&g_rx,
                               sizeof(g_rx) - sizeof(g_rx.crc));
    if (want != g_rx.crc) {
        return FRAME_BAD;
    }

    /* Sequence gaps mean frames were lost or the two sides started at
     * different points. Reported rather than tolerated: silent drift here
     * produces control results that look wrong for no visible reason. */
    if (g_seq_known && g_rx.seq != g_expected_seq) {
        fprintf(stderr, "hitl: sequence gap, expected %u got %u\n",
                g_expected_seq, g_rx.seq);
    }
    g_expected_seq = (uint16_t)(g_rx.seq + 1u);
    g_seq_known = true;
    return FRAME_OK;
}

/* Nothing to prepare: the frame link is stdin and stdout, which the C
 * runtime has already opened by the time main() runs. */
void hal_init(void) { }

void hal_wait_tick(void)
{
    g_have_frame = false;
    while (!g_have_frame) {
        switch (find_frame()) {
        case FRAME_OK:
            g_have_frame = true;
            break;
        case FRAME_BAD:
            /* Skip it and wait for the next. The model is told nothing:
             * replying to a frame that failed its checksum would put a
             * sequence number into the log that never arrived. */
            break;
        case FRAME_EOF:
            /* The model closed the pipe, so the run is over. */
            fflush(stderr);
            _exit(0);
        }
    }

    /* Prepare the reply now so hal_write_duty only fills in the value. */
    memset(&g_tx, 0, sizeof(g_tx));
    g_tx.magic = HITL_MAGIC_FROM_MCU;
    g_tx.seq = g_rx.seq;
}

void hal_read_all(hal_meas_t *m)
{
    m->v_pv = g_rx.v_pv;
    m->i_pv = g_rx.i_pv;
    m->v_bus = g_rx.v_bus;
    m->i_out = g_rx.i_out;
    m->t_ind = g_rx.t_ind;
}

void hal_write_duty(float d)
{
    /* The model is told what the stage is actually doing, not what the
     * control law asked for: with the stage disabled the plant must see zero
     * duty or it would integrate power that never flowed. */
    g_tx.duty = g_pwm_enabled ? d : 0.0f;
    g_tx.crc = hitl_crc16((const uint8_t *)&g_tx,
                          sizeof(g_tx) - sizeof(g_tx.crc));
    if (!write_exact(&g_tx, sizeof(g_tx))) {
        _exit(0);
    }
}

/** Annotate the reply. Called before hal_write_duty; ignored on the board. */
void hitl_set_status(uint8_t phase, uint16_t flags, uint16_t isr_cycles,
                     float v_ref, float i_limit)
{
    g_tx.phase = phase;
    g_tx.flags = flags;
    g_tx.isr_cycles = isr_cycles;
    g_tx.v_ref = v_ref;
    g_tx.i_limit = i_limit;
}

void hal_pwm_enable(void) { g_pwm_enabled = true; }
void hal_pwm_disable(void) { g_pwm_enabled = false; }

/* No bootstrap capacitor exists here. The phase still runs so the state
 * machine follows the same path it will on the board. */
void hal_precharge_bootstrap(void) { }

/* The plant model raises overcurrent by driving i_out past the trip, which
 * the supervisor sees through its measurements. There is no separate
 * comparator to report. */
bool hal_fault_active(void) { return (g_rx.flags & HITL_RX_FLAG_FAULT) != 0u; }

/* Read once, at first use. getenv on every control period would be a syscall
 * inside the loop this harness exists to keep deterministic.
 *
 * Zero, and any board build, leaves main.c on the compiled-in interval. */
uint32_t hitl_sweep_interval_ticks(void)
{
    static uint32_t cached;
    static bool read_once;
    if (!read_once) {
        const char *s = getenv("HITL_SWEEP_INTERVAL_TICKS");
        cached = (s != NULL) ? (uint32_t)strtoul(s, NULL, 10) : 0u;
        read_once = true;
    }
    return cached;
}
/* The model watches HITL_FLAG_FAULT_CLEAR in the reply, so there is nothing
 * to do here. On the board this clears the HRTIM fault flag. */
void hal_fault_clear(void) { }
bool hal_pgood(void) { return true; }

/* Meaningless in lock step, and deliberately so: timing is measured on the
 * board with the cycle counter, not here. */
uint32_t hal_micros(void) { return 0; }

void hal_led_heartbeat(bool on) { (void)on; }
void hal_led_fault(bool on) { (void)on; }

/* stderr, so diagnostics cannot corrupt the frame stream on stdout. */
void hal_log(const uint8_t *buf, size_t n)
{
    fwrite(buf, 1, n, stderr);
}
