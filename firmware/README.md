# PDU v1 firmware

Firmware for the MPPT power distribution unit: STM32G474, synchronous buck
48 V to 24 V, 14 A, with a CV loop under a perturb-and-observe tracker.

## Why this lives in the same repository as the model

The loop model in `src/analysis/cv_loop_model.py`, the HITL plant in
`src/hitl/` and this firmware are not independent. Ten constants are shared
with the loop model (the integrator gains, the notch coefficients, the
inductor branch resistance, the control period), the HITL plant reads its
electrical constants straight from `include/params.h`, and the wire protocol
that carries the hardware-in-the-loop tests is declared on both sides. Split across two repositories,
those would drift, and the drift would be silent: the HITL would keep running
and quietly measure the wrong thing.

Keeping them together makes that coupling visible and testable. Shared
constants are cross-checked from Python (`test/test_shared_constants.py`),
and Python reads the header through one parser, `src/utils/params_h.py`.

## Layout

    include/    public headers: the HAL contract, parameters, module APIs
    src/        control, MPPT and supervision, identical in both build modes
    src/hal/    the only code that differs between board and HITL
    test/       logic tests that run on the host
    vendor/     CMSIS core and device headers, startup file, linker scripts

## Build modes

`hal_board.c` targets the STM32G474. `hal_hitl.c` speaks the lock-step frame
protocol to the Python plant model over stdin and stdout. Nothing above the
HAL knows which is in use; if a module ever needs to know, the HAL is wrong.

    make                          HITL binary, $PDU_HITL_BIN or /tmp/pdu_hitl
    make test                     host unit tests
    make -f Makefile.board        board image, MCU=nucleo (default) or board
    make -f Makefile.board flash  program over ST-LINK with OpenOCD

## Status

Control law, tracker with global sweep, and supervisor complete and exercised
in HITL. `hal_board.c` has layer 1 (clocks, GPIO, TIM6 tick, TIM2 micros);
the ADC, HRTIM and COMP/DAC layers need the board and are still stubs, so a
board image today never leaves STOP. See the firmware guide for the plan.
