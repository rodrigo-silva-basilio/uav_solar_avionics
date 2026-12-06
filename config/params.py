"""Parameters of the energy model. All analysis scripts import from here."""

# Time and integration
DAY_HOURS: float = 24.0
STEP_H: float = 0.25  # integration step, 15 min

# Converter efficiency
# Static conversion efficiency. tools/efficiency_inventory.py gives 0.972 to
# 0.980, and 0.97 is the conservative end.
ETA_CONVERSION: float = 0.97
# Dynamic tracking efficiency, uniform irradiance (Ishaque 2014).
ETA_TRACKING: float = 0.98
MPPT_EFFICIENCY: float = ETA_CONVERSION * ETA_TRACKING  # used by v0

# PV generation, v0 (clear-sky half-sine)
PV_PEAK_POWER_W: float = 275.0  # AtlantikSolar reference, 45 N, solstice
SUNRISE_H: float = 6.0
SUNSET_H: float = 19.5

# Load (constant sink)
# Level flight in calm air, AtlantikSolar (Oettershagen 2017). Climb and wind
# are excluded (lower bound).
LOAD_POWER_W: float = 45.0

# Battery: 6S12P, 72 x Panasonic NCR18650B
# Rated cell capacity (3.2 Ah), not the typical 3.35 Ah.
BATTERY_CAPACITY_AH: float = 38.4  # 12P x 3.2 Ah
BATTERY_NOMINAL_V: float = 21.6    # 6S x 3.6 V, nameplate only, not in the ODE
BATTERY_CAPACITY_WH: float = BATTERY_CAPACITY_AH * BATTERY_NOMINAL_V  # 829 Wh
INITIAL_SOC: float = 0.50
MIN_SOC: float = 0.20  # depth-of-discharge floor
MAX_SOC: float = 1.0

# PV cell: SunPower C60, bin H (datasheet 001-66352 Rev A4)
CELL_AREA_M2: float = 0.015333
CELL_VMP_V: float = 0.577
CELL_VOC_V: float = 0.684
CELL_ISC_A: float = 6.26          # series string: independent of N_CELLS
CELL_PMP_W: float = 3.38
CELL_EFF_STC: float = 0.2204      # Pmp / (area x 1000 W/m2)
CELL_TC_V_PER_C: float = -1.8e-3  # V/degC per cell
CELL_TC_P_PER_C: float = -0.0032  # relative power per degC

# Array
# 2 wings x 42 cells. Vmp at STC is 48.5 V, Voc at -20 degC is 64.3 V.
N_CELLS: int = 84
ARRAY_CELL_AREA_M2: float = N_CELLS * CELL_AREA_M2  # 1.288 m2
# AS-2 carries 1.350 m2 of modules (Oettershagen, arXiv:1703.07385, Table 1).

# Mismatch and wiring allowance, assumed and not measured.
ETA_MISMATCH_WIRING: float = 0.97

# Chordwise camber factor for 2020, day 258 (src/analysis/camber_factor.py).
# window_sweep sets it per year and window.
ETA_CAMBER: float = 0.9601

# Cell temperature (NOCT model)
# Pessimistic in flight: about 12 K measured on AtlantikSolar against 31 K
# here (Oettershagen, arXiv:1703.07385, eq. 10).
NOCT_C: float = 45.0

# PVGIS 5.3 hourly irradiance (v1)
PVGIS_ENDPOINT: str = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"
PVGIS_RADDATABASE: str = "PVGIS-SARAH3"
PVGIS_RADDATABASE_FALLBACK: str = "PVGIS-SARAH2"
# Pampilhosa da Serra.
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

# Persistence window (v1)
# Zero-based day: 15 September in 2020, 16 September in common years.
SIM_START_DAY: int = 258
SIM_N_DAYS: int = 7

# Open-circuit voltage against SoC, NCR18650B, rested
# Rested curve, slightly above the datasheet 0.2C discharge curve.
BATTERY_SERIES: int = 6
OCV_SOC_POINTS: tuple[float, ...] = (
    0.00, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 1.00)
OCV_CELL_V: tuple[float, ...] = (
    2.50, 3.20, 3.42, 3.53, 3.62, 3.70, 3.79, 3.87, 3.95, 4.05, 4.18)
