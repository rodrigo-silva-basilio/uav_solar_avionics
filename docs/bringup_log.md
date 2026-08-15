# Bring-up log

## Silicon revision

| | |
|---|---|
| Date | 15 August 2026 |
| Part | Nucleo-G474RE, dev board (not the PDU board) |
| DBGMCU_IDCODE | 0x20036469 |
| REV_ID | 0x2003, marking X |
| DEV_ID | 0x469, STM32G474 |
| Read with | OpenOCD 0.12, ST-LINK/V3 (V3J16M9), SWD |

Revision X carries the fix for the ADC multiplexer erratum in ES0430, so the
sampling sequence needs no workaround on this part.

Board parts must be read separately once they arrive: the revision of a
development board says nothing about the revision of parts bought later.

## ISR cycle budget

| | |
|---|---|
| Date | 15 August 2026 |
| Part | Nucleo-G474RE, dev board |
| Clock | 170 MHz, boost mode, 4 wait states, caches on |
| control_step, hard float | 133 typical, 207 worst case |
| control_step, soft float | 1578 typical, 1695 worst case |
| Budget | 17000 cycles per 100 us period |
| Worst case used | 1.22 per cent |

Measures control_step alone. The ADC read, the timer write and interrupt
entry and exit are not included, and are hundreds of cycles rather than
thousands, so the margin absorbs them.

The soft float figure matters on its own: with the float ABI set wrongly
the loop would still fit in a tenth of the period.
