"""Parameters of the energy model. All analysis scripts import from here."""

# --- Time and integration ---
DAY_HOURS: float = 24.0
STEP_H: float = 0.25  # integration step, 15 min

# --- Converter efficiency ---
# The lumped 0.95 of the SPV1020 reference is split into two factors that
# are measured in different ways. Their product, 0.9506, keeps the baseline.
#
# Static conversion loss of the synchronous buck, measurable on the bench.
# The loss inventory (Qoss, Qrr, Qg, dead time, capacitor ESR, copper, core),
# weighted by the base window's power profile, gives 0.972 to 0.980 with the
# auxiliary supply. 0.97 is the conservative edge. Going from 0.95 to 0.98
# moves unmet energy over the window by 115 Wh.
ETA_CONVERSION: float = 0.97
# Dynamic tracking efficiency of the MPPT under changing irradiance,
# measurable in HITL. Upper end of the published range for uniform
# irradiance (Ishaque 2014, P&O 98.3 %). Partial shading is not covered.
ETA_TRACKING: float = 0.98
MPPT_EFFICIENCY: float = ETA_CONVERSION * ETA_TRACKING  # used by v0

# --- PV generation, v0 (clear-sky half-sine) ---
PV_PEAK_POWER_W: float = 275.0  # AtlantikSolar reference, 45 N, solstice
SUNRISE_H: float = 6.0
SUNSET_H: float = 19.5

# --- Load (constant sink) ---
# Level flight in calm air on the AtlantikSolar reference platform (5.6 m
# span, 6.9 kg): about 40 to 46 W at 8.3 to 9 m/s. Climb (peaks near 450 W)
# and wind are excluded, which makes this a floor. The trajectory study
# (J. Abecasis) would refine it with a mission profile.
LOAD_POWER_W: float = 45.0

# --- Battery: 6S12P, 72 x Panasonic NCR18650B ---
# The Coulomb count integrates charge, dSoC/dt = I_bat / Q. Rated cell
# capacity (3.2 Ah) is used. The typical value is 3.35 Ah.
BATTERY_CAPACITY_AH: float = 38.4  # 12P x 3.2 Ah
BATTERY_NOMINAL_V: float = 21.6    # 6S x 3.6 V, nameplate only, not in the ODE
BATTERY_CAPACITY_WH: float = BATTERY_CAPACITY_AH * BATTERY_NOMINAL_V  # 829 Wh
INITIAL_SOC: float = 0.50
MIN_SOC: float = 0.20  # depth-of-discharge floor
MAX_SOC: float = 1.0

# --- PV cell: SunPower C60, bin H (datasheet 001-66352 Rev A4) ---
# Area checked by reproducing the datasheet efficiency of bins G to J to
# within 0.2 pp (125 x 125 mm pseudo-square, 160 mm wafer).
CELL_AREA_M2: float = 0.015333
CELL_VMP_V: float = 0.577
CELL_VOC_V: float = 0.684
CELL_ISC_A: float = 6.26          # series string: independent of N_CELLS
CELL_PMP_W: float = 3.38
CELL_EFF_STC: float = 0.2204      # Pmp / (area x 1000 W/m2)
CELL_TC_V_PER_C: float = -1.8e-3  # V/degC per cell
CELL_TC_P_PER_C: float = -0.0032  # relative power per degC

# --- Array ---
# 84 cells = 2 wings x 42 (6 x 7). Vmp at STC is 48.5 V, matching the 48 V
# converter input. Voc at -20 degC is 64.3 V, which leaves 15.7 V to the
# INA240 (80 V) and 35.7 V to the 100 V MOSFET. The electrical design holds
# up to 96 cells.
N_CELLS: int = 84
ARRAY_CELL_AREA_M2: float = N_CELLS * CELL_AREA_M2  # 1.288 m2
# The AtlantikSolar AS-2 wing carries 1.350 m2 of solar modules (Oettershagen,
# arXiv:1703.07385, Table 1: 4 x 0.184 + 2 x 0.307 m2), i.e. 88 cells of this
# size, and flew 81 h without landing. This array is 95.4 % of that area. The
# same report lists the cells as SunPower E60, from the same 125 mm family.
# Reducing the array to 1.125 m2 (75 %, as in Saloio et al. 2023) costs
# 469 Wh over the window.

# Mismatch and wiring allowance, assumed and not measured.
ETA_MISMATCH_WIRING: float = 0.97

# Chordwise camber factor for 2020, day 258 (src/analysis/camber_factor.py).
# It falls with the beam fraction (diffuse is 26 % of irradiance in clear
# years and 56 % in cloudy ones). window_sweep therefore sets it per year and
# window.
ETA_CAMBER: float = 0.9601

# --- Cell temperature (NOCT model) ---
# NOCT 45 degC is module-typical. Since NOCT assumes 1 m/s of wind, the model
# is pessimistic for a wing at 8 to 10 m/s. It gives a 31.2 K rise at 1000 W/m2
# against about 12 K measured in flight on AtlantikSolar (Oettershagen,
# arXiv:1703.07385, eq. 10). At 0.3 %/K that bounds the bias at about 356 Wh
# of harvest over the window. One flight point is not enough to replace it.
NOCT_C: float = 45.0

# --- PVGIS 5.3 hourly irradiance (v1) ---
PVGIS_ENDPOINT: str = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"
PVGIS_RADDATABASE: str = "PVGIS-SARAH3"
PVGIS_RADDATABASE_FALLBACK: str = "PVGIS-SARAH2"
# Mission location: Pampilhosa da Serra, central Portugal interior, an area
# with a high historical fire incidence.
LATITUDE: float = 40.05
LONGITUDE: float = -7.95
PVGIS_ANGLE: float = 0.0       # horizontal plane: in-plane irradiance = GHI
PVGIS_ASPECT: float = 0.0      # irrelevant at angle 0
PVGIS_PVCALCULATION: int = 0   # raw irradiance, no PVGIS PV model
PVGIS_COMPONENTS: int = 1      # beam, diffuse and reflected separately
PVGIS_OUTPUTFORMAT: str = "json"
PVGIS_START_YEAR: int = 2020   # one representative year
PVGIS_END_YEAR: int = 2020
PVGIS_CACHE_DIR: str = "data"

# --- Persistence window (v1) ---
# Mid-September: fire risk is still high and generation is well below the
# June peak. The day is a zero-based index into the hourly series: 258 is
# 15 September in 2020 (a leap year) and 16 September in common years.
SIM_START_DAY: int = 258
SIM_N_DAYS: int = 7

# --- Open-circuit voltage against SoC, NCR18650B, rested ---
# Sits 0.02 to 0.10 V above the datasheet 0.2C discharge curve between 20 and
# 100 % SoC, as a rested curve should. Using the 0.2C curve instead would cost
# 13 Wh of usable energy, while the mission discharge is about 0.05C. Internal
# resistance is ignored: this is OCV, not terminal voltage under load.
BATTERY_SERIES: int = 6
OCV_SOC_POINTS: tuple[float, ...] = (
    0.00, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 1.00)
OCV_CELL_V: tuple[float, ...] = (
    2.50, 3.20, 3.42, 3.53, 3.62, 3.70, 3.79, 3.87, 3.95, 4.05, 4.18)
