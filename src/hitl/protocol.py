"""Frame format shared with the firmware.

Mirrors firmware/include/hitl_protocol.h. The two sides run in lock step:
the model sends measurements, the firmware answers with a duty cycle, and
nothing consults a clock. Line rate therefore affects how long a run takes
and nothing else.

Layouts are declared twice, once here and once in C, which is exactly the
duplication that goes wrong quietly. test_protocol checks the sizes agree and
round-trips a frame through the firmware to confirm the fields land where
both sides expect.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

MAGIC_TO_MCU = 0x5A5A
MAGIC_FROM_MCU = 0xA5A5

# Little endian, packed. Matches __attribute__((packed)) on Cortex-M and x86.
RX_FORMAT = "<HH5fBH"   # magic, seq, five measurements, flags, crc
TX_FORMAT = "<HHfffBHHH"  # magic, seq, duty, v_ref, i_limit, phase,
                         # flags, isr_cycles, crc

RX_SIZE = struct.calcsize(RX_FORMAT)
TX_SIZE = struct.calcsize(TX_FORMAT)

FLAG_CC_ACTIVE = 1 << 0
FLAG_FAULT = 1 << 1
FLAG_LATCHED = 1 << 2
FLAG_AT_D_MIN = 1 << 3
FLAG_AT_D_MAX = 1 << 4
FLAG_T_SENSOR_BAD = 1 << 5
FLAG_PWM_ON = 1 << 6
FLAG_FAULT_CLEAR = 1 << 7
FLAG_SWEEPING = 1 << 8

# Model to firmware
RX_FLAG_FAULT = 1 << 0

PHASE_NAMES = {0: "stop", 1: "precharge", 2: "running", 3: "fault"}


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE, as hitl_crc16."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def pack_measurements(seq: int, v_pv: float, i_pv: float, v_bus: float,
                      i_out: float, t_ind: float, flags: int = 0) -> bytes:
    """One measurement frame, ready to send."""
    body = struct.pack("<HH5fB", MAGIC_TO_MCU, seq & 0xFFFF,
                       v_pv, i_pv, v_bus, i_out, t_ind, flags & 0xFF)
    return body + struct.pack("<H", crc16(body))


@dataclass
class Reply:
    seq: int
    duty: float
    v_ref: float
    i_limit: float
    phase: int
    flags: int
    isr_cycles: int

    @property
    def phase_name(self) -> str:
        return PHASE_NAMES.get(self.phase, f"unknown({self.phase})")

    def flag_names(self) -> list[str]:
        names = [("cc", FLAG_CC_ACTIVE), ("fault", FLAG_FAULT),
                 ("latched", FLAG_LATCHED), ("at_d_min", FLAG_AT_D_MIN),
                 ("at_d_max", FLAG_AT_D_MAX),
                 ("t_sensor_bad", FLAG_T_SENSOR_BAD),
                 ("pwm_on", FLAG_PWM_ON),
                 ("sweeping", FLAG_SWEEPING)]
        return [n for n, bit in names if self.flags & bit]


def unpack_reply(raw: bytes) -> Reply:
    """Parse a reply frame, raising if it is not intact."""
    if len(raw) != TX_SIZE:
        raise ValueError(f"reply is {len(raw)} bytes, expected {TX_SIZE}")
    (magic, seq, duty, v_ref, i_limit, phase, flags, isr,
     crc) = struct.unpack(TX_FORMAT, raw)
    if magic != MAGIC_FROM_MCU:
        raise ValueError(f"bad magic {magic:#06x}")
    if crc != crc16(raw[:-2]):
        raise ValueError("bad checksum")
    return Reply(seq, duty, v_ref, i_limit, phase, flags, isr)
