# PDU v1 firmware

Firmware for the MPPT power distribution unit: STM32G474, synchronous buck
48 V to 24 V, 14 A, with a CV loop under a perturb-and-observe tracker.

## Why this lives in the same repository as the model

The plant model in `src/model` and this firmware are not independent. Twelve
constants are shared — the integrator gains, the notch coefficients, the
inductor branch resistance, the control period — and so is the wire protocol
that carries the hardware-in-the-loop tests. Split across two repositories,
those would drift, and the drift would be silent: the HITL would keep running
and quietly measure the wrong thing.

Keeping them together makes that coupling visible and testable. Shared
constants are cross-checked from Python; see `test/`.

## Layout

    include/    public headers: the HAL contract, parameters, module APIs
    src/        control, MPPT and supervision, identical in both build modes
    src/hal/    the only code that differs between board and HITL
    test/       logic tests that run on the host
    docs/       design notes not belonging in a header

## Build modes

`hal_board.c` targets the STM32G474. `hal_hitl.c` speaks the lock-step UART
protocol to the Python plant model. Nothing above the HAL knows which is in
use; if a module ever needs to know, the HAL is wrong.

## Status

Skeleton. See `guia_firmware_v1.md` for the plan this follows.
