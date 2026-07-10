# --- Time / integration ---
DAY_HOURS: float = 24.0
STEP_H: float = 0.25  # integration step (15 min)

# --- PV array (shared v0/v1) ---
MPPT_EFFICIENCY: float = 0.95   # MPPT converter efficiency (SPV1020 ref.)

# --- PV generation, v0 (clear-sky half-sine proxy) ---
PV_PEAK_POWER_W: float = 275.0  # array peak (AtlantikSolar ref., 45N, solstice)
SUNRISE_H: float = 6.0
SUNSET_H: float = 19.5

# --- Load (v0/v1: constant sink) ---
# Cruise load, level flight in calm air. Sourced from ETH AtlantikSolar
# reference platform (5.6 m span, 6.9 kg): ~40-46 W at 8.3-9 m/s, ~45 W
# typical. PROVISIONAL: excludes climb (~450 W peaks) and wind penalty;
# a level-flight floor, so the model is optimistic on load. To be replaced
# by Joao's mission-model output once available.
LOAD_POWER_W: float = 45.0

# --- Battery (6S12P, 72x Panasonic NCR18650B) ---
# Charge is the source of truth for the Coulomb-count ODE (dSoC/dt = -I_bat / Q).
# Rated cell capacity (3.2 Ah) used deliberately over typical (3.35 Ah): a
# feasibility study must not rest on best-case cell performance.
BATTERY_CAPACITY_AH: float = 38.4   # 12P * 3.2 Ah (rated)
BATTERY_NOMINAL_V: float = 21.6     # 6S * 3.6 V (nameplate only, NOT for ODE)
BATTERY_CAPACITY_WH: float = BATTERY_CAPACITY_AH * BATTERY_NOMINAL_V  # ~829 Wh
INITIAL_SOC: float = 0.50
MIN_SOC: float = 0.20   # Li-ion DoD floor
MAX_SOC: float = 1.0

# --- PV generation, v1 (P_pv = G * area * eta_cell * eta_mppt) ---
# ASSUMED, AtlantikSolar AS-3 class (SunPower C60 mono). Confirm vs chosen panel.
PANEL_AREA_M2: float = 1.5
CELL_EFFICIENCY: float = 0.22
PACKING_EFFICIENCY: float = 0.83   # cell->array losses (packing, mismatch, wiring)
# Coherence: 1.5 * 0.22 * 1000 W/m^2 ~= 330 W cell gross vs 275 W array peak
# => ~83% packing/thermal/MPPT at peak. v0 peak and (area,eff) describe the
# same array by two paths; keep them consistent if either changes.

# --- PVGIS (v1 hourly irradiance) ---
PVGIS_ENDPOINT: str = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"
PVGIS_RADDATABASE: str = "PVGIS-SARAH3"
PVGIS_RADDATABASE_FALLBACK: str = "PVGIS-SARAH2"
# Mission location: Pampilhosa da Serra / Serra da Lousa region, central
# Portugal interior. High historical fire incidence. Revisable mission choice.
LATITUDE: float = 40.05
LONGITUDE: float = -7.95
PVGIS_ANGLE: float = 0.0         # horizontal plane -> plane irradiance = GHI
PVGIS_ASPECT: float = 0.0        # irrelevant at angle=0
PVGIS_PVCALCULATION: int = 0     # raw irradiance, no internal PV model
PVGIS_COMPONENTS: int = 1        # split beam/diffuse/reflected
PVGIS_OUTPUTFORMAT: str = "json"
PVGIS_START_YEAR: int = 2020     # single representative year, bounds download
PVGIS_END_YEAR: int = 2020
PVGIS_CACHE_DIR: str = "data"

# --- Persistence simulation window (v1) ---
# Fire-season worst case for energy: late September. Fire risk still high while
# generation has already declined from the June peak.
SIM_START_DAY: int = 258   # ~15 Sep (zero-based day-of-year index)
SIM_N_DAYS: int = 7

# --- OCV(SoC) curve, NCR18650b, ~0.2C rested approximation ---
# Points read off the 0.2C discharge curve (Panasonic NCR18650b datasheet).
# APPROXIMATE (verify against the graph). Used over the [MIN_SOC, MAX_SOC] band.
# R_int ignored: this is OCV(SoC), not terminal voltage under load.
BATTERY_SERIES = 6  # 6S
OCV_SOC_POINTS = (0.00, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 1.00)
OCV_CELL_V     = (2.50, 3.20, 3.42, 3.53, 3.62, 3.70, 3.79, 3.87, 3.95, 4.05, 4.18)