# --- Time / integration ---
DAY_HOURS: float = 24.0
STEP_H: float = 0.25  # integration step (15 min)

# --- PV array (shared v0/v1) ---
# --- Converter efficiency (split) ---
# The legacy lumped 0.95 came from an SPV1020 reference and fused two
# effects with different magnitudes, different measurement paths and
# different owners. Decomposing it must not move the baseline: no new
# measurement justifies a change, so both nominals are chosen inside their
# evidence bands and their product reproduces 0.95 to 0.06 %.
#
# Static conversion loss of the synchronous buck. Bench-measurable.
# Budget impact over the window is small, order +/-135 Wh.
ETA_CONVERSION: float = 0.97
# Dynamic tracking efficiency: how well the algorithm holds the maximum
# power point while irradiance changes. HITL-measurable, and the largest
# lever this column can actually measure. Upper end of the literature
# ladder for uniform irradiance (Ishaque 2014, P&O 98.3 %). Partial
# shading of the string would be far worse and is a separate mission risk.
ETA_TRACKING: float = 0.98
# Product, kept for v0 and any legacy caller.
MPPT_EFFICIENCY: float = ETA_CONVERSION * ETA_TRACKING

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

# --- PV cell: SunPower C60, bin H (datasheet #001-66352 Rev A4) ---
# Reference cell (D6). Area verified by reproducing datasheet efficiency
# across bins G-J to <0.2 pp (pseudo-square 125x125 mm, d=160 mm wafer).
CELL_AREA_M2: float = 0.015333
CELL_VMP_V: float = 0.577
CELL_VOC_V: float = 0.684
CELL_ISC_A: float = 6.26          # series string: independent of N_CELLS
CELL_PMP_W: float = 3.38
CELL_EFF_STC: float = 0.2204      # Pmp / (area * 1000). NOT a round 0.22
CELL_TC_V_PER_C: float = -1.8e-3  # per cell, V/degC
CELL_TC_P_PER_C: float = -0.0032  # relative power, per degC

# --- Array (D6: decision, not assumption) ---
# 84 = 2 wings x 42 (6x7). Vmp,STC 48.5 V (consistent with the 48 V nominal
# bus decision), Voc(-20 C) = 64.3 V: 15.7 V margin to INA240 (80 V), 35.7 V
# to the 100 V MOSFET. Electrical design holds for any N <= 96.
N_CELLS: int = 84
ARRAY_CELL_AREA_M2: float = N_CELLS * CELL_AREA_M2   # 1.288 m2
# The earlier note here read "86 % of 1.5 m2 wing". Both halves were
# unsourced: no wing area is defined anywhere in this file, nothing in the
# model reads one, and the percentage was therefore an orphan claim
# propping up the single most sensitive axis of the whole energy model.
#
# Sourced 20 August against the primary reference. The airframe is the
# AtlantikSolar wing. Oettershagen, "High-Fidelity Solar Power Income
# Modeling for Solar-Electric UAVs" (ETH Zurich, arXiv:1703.07385),
# Table 1, gives the six solar module areas of the AS-2:
#
#     A[1,3,4,6] = 0.184 m2  (x4)
#     A[2,5]     = 0.307 m2  (x2)   ->  1.350 m2
#
# which closes with 88 cells x 0.015333 = 1.349 m2. The same report names
# the cells as SunPower E60 (section 2.2, and the SunPower 2013 datasheet
# in its bibliography); Parada 2016 section 1.4 calls them C60 and is
# wrong, though both are the same 125 mm pseudo-square family.
#
# This array is 1.288 m2, i.e. 95.4 % of an area demonstrated over an
# 81.5-hour continuous flight on that wing. The packing premise is
# therefore conservative against flown hardware, not optimistic.
#
# Sensitivity, measured 20 August: dropping the array to 1.125 m2 -- the
# 75 % that Saloio et al. 2023 assume -- costs 471 Wh over the window and
# turns 2016 and 2017 from persisting to not. That is twice the largest
# declared model uncertainty, so the number matters even though the
# premise now looks safe.
ETA_MISMATCH_WIRING: float = 0.97  # engineering allowance, declared, not measured.
                                   # Replaces PACKING_EFFICIENCY, which conflated
                                   # geometry, cell temperature and MPPT (derived
                                   # from an STC-vs-solstice power ratio).

ETA_CAMBER: float = 0.9584  # baseline 2020; see camber_factor.py.
                            # NOT year-independent: the diffuse fraction runs
                            # 26 % in clear years to 56 % in cloudy ones, and
                            # the penalty falls away with diffuse light, so
                            # window_sweep overrides this per year.

# --- Cell temperature (NOCT model) ---
# The actual fix: cell temperature was previously unmodeled, hidden inside
# the 0.83 fudge. NOCT 45 C is module-typical.
#
# Known to be pessimistic, and by how much. NOCT is defined at 1 m/s wind;
# this wing cruises at 8 to 10 m/s, and forced convection is exactly what
# the definition excludes. At 1000 W/m2 this model gives a 31.2 K rise,
# while AtlantikSolar measured about 12 K in flight at cruise speed near
# peak insolation on a comparable wing-mounted array (Oettershagen,
# arXiv:1703.07385, eq. 10). At 0.3 %/K the 19.2 K gap is 5.8 % of
# harvest, or roughly 356 Wh over the window -- larger than any declared
# model uncertainty, and on the safe side.
#
# Deliberately not changed to 12 K: one flight point is not a curve, and
# the ambient and altitude differ. A model known to be pessimistic by a
# stated amount is worth more than one that happens to be right.
NOCT_C: float = 45.0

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