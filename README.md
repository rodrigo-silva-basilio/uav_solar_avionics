# uav_solar_avionics

Power electronics for a solar-powered UAV. The repository holds an energy
model of the mission, the design and firmware of a maximum power point
tracking (MPPT) converter, and a closed-loop bench in which that firmware runs
against a model of the converter and the solar array.

This was an independent summer project by a student of Instituto Superior
Técnico, with no academic affiliation or advisors. The full write-up is
`report/uav_pdu_report.pdf`.

## Background

The wider study asks whether a small solar aircraft can stay airborne for
days over Pampilhosa da Serra, in central Portugal, during the wildfire
season. This repository covers the power chain from the array to the battery.

At its center is a synchronous buck converter from the 48 V array to the
24 V battery bus, rated at 14 A and controlled by an STM32G474. A voltage
loop holds the array at the reference set by a perturb and observe tracker.

The reference airframe is the ETH Zurich AtlantikSolar AS-2, fitted with 84
SunPower C60 cells (1.29 m²) and a 6S12P pack of Panasonic NCR18650B cells.
Flight load, mass, cruise speed and maneuver envelope come from the companion
trajectory and fleet sizing study by João Abecasis.

## Main results

Over the seven days from 15 September 2020, the array harvests 6185 Wh
against a consumption of 7560 Wh at a 45 W flight load. In that window
1676 Wh of load go unserved, and the battery spends 42 h at its lower limit.

With the same window in each year from 2016 to 2020, the sustainable power
ranges from 36.8 W to 53.3 W and two of the five years persist. Sweeping every
seven-day window from June to mid-October shows that no start month persists
in every year. July does best, with 77% of its windows persisting.

Window and weather move the unserved energy by up to 1999 Wh. For comparison,
the largest model uncertainty (mismatch) moves it by 186 Wh, and the
conversion and tracking efficiencies by 115 Wh and 114 Wh over their bands.
Whether the mission closes therefore depends mainly on the window and the year.

On the software-in-the-loop bench, the tracking efficiency under uniform
light is 99.99% in steady state and 99.7% to 99.8% during a 30 °/s roll. A
cloud edge fifty times faster than the EN 50530 ramps brings it to between
89.4% and 96.2%, depending on the phase of the tracker when the edge arrives.

## Repository layout

    config/params.py     model constants, each with its source
    src/model/           energy model: cell temperature, battery, multi-day integration
    src/utils/           PVGIS download and cache, header parser, plotting
    src/analysis/        standalone studies, one question each
    src/hitl/            plant model and lock-step harness for the firmware
    firmware/            converter firmware for the STM32G474 (see firmware/README.md)
    bench/               cycle-count benchmark of the control step on the MCU
    tools/               consistency checks and supporting analyses
    report/              LaTeX source of the report and its figures
    data/                cached PVGIS hourly series, 2016 to 2020

Each study in `src/analysis/` prints a table. The main ones are:

- `sensitivity.py`: how much each premise moves the result
- `window_sweep.py`: mission window and year
- `season_sweep.py`: every seven-day window from June to mid-October, all years
- `cv_loop_model.py`: small-signal model of the voltage loop, with margins and crossover
- `pdu_shading.py`, `camber_tracking.py`, `sweep_cost.py`: partial shading,
  the global sweep and its cost

`inductor_envelope.py`, `cap_sizing.py` and `current_conditions.py` are early
sizing scripts. Their defaults predate the final board.

## Running it

You need Python 3.10 or later. The firmware tests need `gcc` and `make`, and
the board build needs `arm-none-eabi-gcc`.

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

    python3 -m src.main                        # baseline run, writes two plots
    python3 -m src.analysis.sensitivity
    python3 -m src.analysis.window_sweep

    make -C firmware test                      # C unit tests
    make -C firmware                           # HITL binary
    PYTHONPATH=. python3 -m pytest -q          # Python tests, HITL included
    PYTHONPATH=. python3 -m src.hitl.stimuli   # the HITL stimulus matrix
    make count-checks                          # every suite, with a pass/fail total

Hourly irradiance and air temperature in `data/` come from PVGIS 5.3
(European Commission, Joint Research Centre). If you delete the cache, the
first run downloads it again.

## Limitations

Cell temperature follows the NOCT model, which describes a module in still
air. In flight the AtlantikSolar measured a much smaller rise. Because of
this, the model underestimates the harvest by up to about 356 Wh over the
window.

Mismatch and wiring losses are an allowance. They can only be measured once a
wing exists.

The board has been assembled and brought up. Efficiency, thermal and
closed-loop tests need a load and instruments that were not available.
Therefore, the conversion efficiency of 0.97 remains a design estimate, and
the tracking efficiency comes from simulation. Chapter 8 of the report gives
the test protocol with its predicted values.

All weather data are from one site, over five years.

## Sources

Reference platform figures are from Oettershagen et al., "Design of small
hand-launched solar-powered UAVs: From concept study to a multi-day world
endurance record flight", Journal of Field Robotics 34(7), 2017. Dynamic
tracking figures are from Ishaque, Salam and Lauss, Applied Energy 119,
2014. Cell data are from the SunPower C60 datasheet 001-66352 Rev A4, and
battery data from the Panasonic NCR18650B datasheet. See the report for the
full list.

## License and citation

The code is under the MIT License (`LICENSE`). The CMSIS files in
`firmware/vendor/` keep their own licenses. To cite this work, use
`CITATION.cff`.

Claude (Anthropic) was used for language review, code checks and
organization of the repository. The author takes responsibility for all
content.
