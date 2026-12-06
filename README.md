# uav_solar_avionics

Power chain of a solar-powered UAV, from the solar array to the battery. The
repository has the energy model of the mission, the firmware of an MPPT buck
converter for the STM32G474 and a software-in-the-loop bench where that
firmware runs against a model of the converter and the array.

This was an independent summer project, done as a student of Instituto
Superior Técnico with no academic advisors. The report is in
`report/uav_pdu_report.pdf`.

## Overview

The aircraft is meant for wildfire surveillance over Pampilhosa da Serra, in
central Portugal, and should stay airborne for several days. The reference
airframe is the AtlantikSolar AS-2 (ETH Zurich), with 84 SunPower C60 cells
and a 6S12P pack of NCR18650B cells. Flight load, mass and cruise speed come
from the trajectory study by João Abecasis.

The converter is a 14 A synchronous buck from the 48 V array to the 24 V
battery bus. A perturb and observe tracker sets the array voltage reference,
and a voltage loop holds the array there.

The energy model shows that the mission depends mostly on the time of year
and on the weather. For a seven-day window in mid-September, the sustainable
power over 2016 to 2020 goes from 36.8 W to 53.3 W, against a 45 W load.
On the bench, the tracking efficiency is 99.99% under steady uniform light.
Chapters 3 and 7 of the report have the full results.

## Layout

    config/       model constants and their sources
    src/model/    energy model
    src/analysis/ separate studies (sensitivity, window sweep, loop model, shading)
    src/hitl/     plant model and lock-step harness for the firmware
    src/utils/    PVGIS download and cache, plotting
    firmware/     converter firmware (see firmware/README.md)
    bench/        cycle count of the control step on the MCU
    tools/        consistency checks
    report/       LaTeX source of the report
    data/         cached PVGIS hourly data, 2016 to 2020

`inductor_envelope.py`, `cap_sizing.py` and `current_conditions.py` are from
the component selection stage and their defaults do not match the final board.

## Running

You need Python 3.10 or later. For the firmware tests you also need `gcc` and
`make`, and for the board build `arm-none-eabi-gcc`.

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

To run the baseline model and the main studies:

    python3 -m src.main
    python3 -m src.analysis.sensitivity
    python3 -m src.analysis.window_sweep

To run the tests and the HITL cases:

    make -C firmware test
    make -C firmware
    PYTHONPATH=. python3 -m pytest -q
    PYTHONPATH=. python3 -m src.hitl.stimuli

The irradiance and temperature data come from PVGIS 5.3 (European Commission,
JRC). If the cache in `data/` is deleted, the first run downloads it again.

## Limitations

The board was assembled and brought up, but there was no electronic load or
instruments for the efficiency and thermal tests. Therefore, the 0.97
conversion efficiency is still a design estimate and the tracking efficiency
comes from simulation. Chapter 8 of the report has the test protocol.

Cell temperature uses the NOCT model, which is pessimistic for a wing in
flight. Mismatch and wiring losses are an assumed allowance, and all weather
data are from a single site.

## License

MIT, see `LICENSE`. The CMSIS files in `firmware/vendor/` keep their own
licenses. To cite this work, use `CITATION.cff`.

Claude (Anthropic) was used for language review, code checks and
organization of the repository. The author takes responsibility for all
content.
