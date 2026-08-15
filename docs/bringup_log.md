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
