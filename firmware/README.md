# PDU firmware

Firmware for the MPPT converter, a 14 A synchronous buck from the 48 V array
to the 24 V battery bus, on an STM32G474.

A voltage loop holds the array at a reference set by a perturb and observe
tracker, and a current loop takes over at the current limit. A supervisor
handles start-up, faults and thermal derating.

## Layout

    include/    headers: HAL interface, parameters, module APIs
    src/        control, MPPT, supervisor, main loop (same in both builds)
    src/hal/    hal_board.c (STM32G474) and hal_hitl.c (host)
    test/       unit tests that run on the host
    bringup/    standalone test programs for the Nucleo and the board
    tools/      bench.py, the SWD front end for bringup/bench.c
    vendor/     CMSIS headers, startup file, linker scripts

## Builds

Only the HAL changes between builds. `hal_board.c` drives the STM32G474
peripherals directly through CMSIS. On the host, `hal_hitl.c` exchanges binary
frames over stdin and stdout with the Python plant model in `src/hitl/`, in
lock step, so that the same control code can run against a simulated
converter.

    make                                    HITL binary ($PDU_HITL_BIN, default /tmp/pdu_hitl)
    make test                               host unit tests
    make -f Makefile.board                  board image, MCU=nucleo (default) or MCU=board
    make -f Makefile.board flash            program over ST-LINK with OpenOCD
    make -f Makefile.board bringup PROG=x   one of the programs in bringup/

For the board build you need `arm-none-eabi-gcc` and OpenOCD.

## Shared constants

Several constants appear in the loop model (`src/analysis/cv_loop_model.py`),
the HITL plant and the firmware: the integrator gains, the notch, the
inductor branch resistance and the control period. Python reads them from
`include/params.h` through `src/utils/params_h.py`, and
`test/test_shared_constants.py` fails if the two sides disagree.

## Status

Control, tracking (with a periodic global sweep) and supervision are complete
and tested in the HITL. On the board side, the HAL sets up the clocks, the
HRTIM with dead time, an ADC sequence triggered at mid on-time and the
COMP1/DAC3 overcurrent trip. HRTIM output, ADC trigger and trip routing were
checked on a Nucleo-G474RE with the programs in `bringup/`.

Checks that need the board itself (ADC channel mapping, sense calibration,
dead time at the gates, thermal behavior) are described in chapter 8 of the
report.
