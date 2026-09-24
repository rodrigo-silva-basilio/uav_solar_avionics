# uav_solar_avionics

Energy and control analysis for the power electronics side of a solar UAV
feasibility study. Undergraduate thesis, Aerospace Engineering, Instituto
Superior Técnico.

## What the project is about

The question is whether a small solar-powered aircraft can stay airborne for
days over Pampilhosa da Serra during the fire season. My half of the work is
the power chain: the converter that takes energy from the array, tracks the
array's maximum power point, and charges the battery. The other half, flight
trajectory optimisation, is separate work by a colleague.

The hardware this supports is a synchronous buck converter, 48 V down to 24 V
at 14 A, with the MPPT running on an STM32G474 and a four-layer board I laid
out myself.

## What the model says

Running the seven days from mid-September 2020, the array harvests 6442 Wh
against a consumption of 7560 Wh. That works out at 38.4 W of sustainable
power against a flight load of about 45 W, so the mission does not close.

Taken alone that number is misleading, and finding out why was the most useful
thing this analysis produced. Sweeping the same seven-day window across five
years gives sustainable power anywhere from 38.3 W in 2019 to 57.0 W in 2017.
The verdict changes sign inside normal weather variability, and 2020, the year
the baseline happens to use, is one of the two worst in the sample. Moving the
window to July closes the mission with margin in every year tested.

So the honest conclusion is not that the aircraft cannot do it. It is that
viability is a property of the window and the year, and that the spread from
weather alone is roughly ten times larger than the largest uncertainty in the
model. Whatever this study establishes, it does not establish a yes or no.

## What is in here

`config/params.py` holds every constant. Each one is marked as either a
datasheet figure, a reference platform figure, or a premise I chose, because
the conclusion is a sensitivity statement and a sensitivity statement is only
worth the honesty of the numbers feeding it.

`src/model/` is the energy model: a per-cell array model with explicit cell
temperature from NOCT, a Coulomb-counting battery with an OCV table, and the
multi-day integration.

`src/utils/` fetches hourly irradiance and air temperature from PVGIS and
caches it on disk.

`src/analysis/` holds the standalone studies. Each one answers a single
question and prints a table:

- `cv_loop_model.py` — small-signal model of the voltage loop: margins,
  crossover, settling time against the MPPT period
- `sensitivity.py` — how much each premise moves the verdict
- `window_sweep.py` — mission window and year
- `tilt_sensitivity.py` — array tilt angle
- `inductor_envelope.py` — thermal envelope of the main inductor
- `cap_check.py`, `cap_sizing.py`, `current_conditions.py` — converter
  dimensioning checks
- `pdu_shading.py`, `camber_factor.py`, `camber_tracking.py`,
  `sweep_cost.py` — partial shading, the global sweep and what it costs

`firmware/` is the converter firmware for the STM32G474; see its README.

`src/hitl/` closes the loop between that firmware, compiled for the host,
and a plant model, frame by frame in lock step. It is where the tracking
efficiency is measured.

`tools/check_constants.py` audits the firmware constants that were chosen
rather than derived; `tools/count_checks.sh` runs every suite and counts
the checks, refusing to report a total if any failed.

## Running it

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

    python3 -m src.main                      # baseline run
    python3 -m src.analysis.sensitivity
    python3 -m src.analysis.window_sweep
    python3 -m src.analysis.cv_loop_model

    make -C firmware test                    # C unit tests
    make -C firmware                         # HITL binary
    PYTHONPATH=. python3 -m pytest -q        # Python tests, HITL included
    PYTHONPATH=. python3 -m src.hitl.stimuli # the HITL stimulus matrix
    make count-checks                        # all of the above, counted

The first run pulls a year of hourly data from PVGIS and caches it under
`data/`, which is not tracked. After that it works offline.

## Two decisions worth explaining

**Charge, not energy, drives the battery model.** A battery stores charge, and
the energy you get back depends on the voltage you draw it at, which depends
on how full it is. A model that just adds and subtracts watt-hours
overestimates endurance near the end of a discharge, and that is exactly where
this verdict gets decided.

**Uncertainties and choices are reported in separate tables.** The flight load
and the mission window move the answer more than anything else, but they are
decisions somebody makes, not things nobody has measured. Ranking them
together in one list would suggest they are the same kind of quantity.

## What this does not cover

NOCT is a catalogue figure for a module sitting in free air. Cells laminated
into a wing have no airflow underneath, but they also fly at 9 m/s, and I have
no way to know which effect wins without a measurement. It turns out not to
matter much: the verdict moves 60 Wh across the whole plausible range.

Mismatch and wiring is an allowance, not a measurement, and it is the largest
single uncertainty here at 151 Wh. It only closes once a wing physically
exists.

Tracking efficiency in the energy model is anchored to published figures for
uniform irradiance. Partial shading is analysed separately
(`pdu_shading.py`) and measured on the firmware in the HITL (case (c)); how
often it occurs in flight still depends on the roll distribution from the
trajectory work.

Battery capacity loss in the cold is not modelled at all, and September nights
in the interior get cold enough that it probably should be.

The weather sample is five years at one site, which for a quantity whose
spread dominates the result is not many.

## Sources

Reference platform figures come from Oettershagen et al., *Design of Small
Hand-Launched Solar-Powered UAVs*, Journal of Field Robotics 34(7). The method
for isolating tracking efficiency follows Martinez-Lopez et al., Energies
15(20):7562. Dynamic tracking figures are from Ishaque, Salam and Lauss,
Applied Energy 119:228-236. Irradiance and temperature data are from PVGIS 5.3
(European Commission JRC). Cell parameters are from the SunPower C60 datasheet
001-66352 Rev A4, and battery parameters from the Panasonic NCR18650B
datasheet.