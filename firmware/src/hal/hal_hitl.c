/**
 * @file hal_hitl.c
 * @brief HAL for the host build: frames with the Python plant over
 *        stdin/stdout.
 *
 * The model starts this binary as a subprocess. Moving to a real serial link
 * would only mean replacing read_exact and write_exact.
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

/* Short reads are normal on a pipe. Keep reading until the frame is in. */
static bool read_exact(void *dst, size_t n)
{
    uint8_t *p = dst;
    size_t got = 0;
    while (got < n) {
        ssize_t r = read(STDIN_FILENO, p + got, n - got);
        if (r <= 0) {
            return false;   /* model closed the pipe */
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

typedef enum { FRAME_OK, FRAME_BAD, FRAME_EOF } frame_result_t;

/* Discard bytes until the magic word. A stream joined mid-frame then
 * resynchronises instead of being read as measurements. */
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

    if (g_seq_known && g_rx.seq != g_expected_seq) {
        fprintf(stderr, "hitl: sequence gap, expected %u got %u\n",
                g_expected_seq, g_rx.seq);
    }
    g_expected_seq = (uint16_t)(g_rx.seq + 1u);
    g_seq_known = true;
    return FRAME_OK;
}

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
            /* Dropped without a reply. The log never shows a sequence
             * number that did not arrive intact. */
            break;
        case FRAME_EOF:
            fflush(stderr);
            _exit(0);
        }
    }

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
    /* Report the duty the stage applies, which is zero with the PWM off. */
    g_tx.duty = g_pwm_enabled ? d : 0.0f;
    g_tx.crc = hitl_crc16((const uint8_t *)&g_tx,
                          sizeof(g_tx) - sizeof(g_tx.crc));
    if (!write_exact(&g_tx, sizeof(g_tx))) {
        _exit(0);
    }
}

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

void hal_precharge_bootstrap(void) { }

/* The plant models the comparator and its latch and reports it in the frame
 * flags, as the HRTIM fault flag would on the board. */
bool hal_fault_active(void) { return (g_rx.flags & HITL_RX_FLAG_FAULT) != 0u; }

/* Read once: a getenv per control period would be a syscall in the loop. */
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

/* The model clears its latch when it sees HITL_FLAG_FAULT_CLEAR. */
void hal_fault_clear(void) { }
bool hal_pgood(void) { return true; }

uint32_t hal_micros(void) { return 0; }

void hal_led_heartbeat(bool on) { (void)on; }
void hal_led_fault(bool on) { (void)on; }

/* Diagnostics go to stderr to keep the frame stream on stdout clean. */
void hal_log(const uint8_t *buf, size_t n)
{
    fwrite(buf, 1, n, stderr);
}
