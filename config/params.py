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
LOAD_POWER_W: float = 44.0  # avionics + cruise. Excludes climb peaks (~450 W).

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