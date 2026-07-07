# --- Time / integration ---
DAY_HOURS: float = 24.0
STEP_H: float = 0.25  # integration step (15 min)

# --- PV generation, v0 (clear-sky half-sine proxy) ---
PV_PEAK_POWER_W: float = 275.0  # array peak (AtlantikSolar ref., 45N, solstice)
MPPT_EFFICIENCY: float = 0.95   # MPPT converter efficiency (SPV1020 ref.)
SUNRISE_H: float = 6.0          # generation start (clear-sky proxy)
SUNSET_H: float = 19.5          # generation end (clear-sky proxy)

# --- Load (v0: constant) ---
LOAD_POWER_W: float = 44.0  # avionics + cruise. Excludes climb peaks (~450 W).

# --- Battery ---
BATTERY_CAPACITY_WH: float = 850.0  # 6S, ~39 Ah, 72x Panasonic NCR18650B
INITIAL_SOC: float = 0.50  # arbitrary initial condition for the single-day test
MIN_SOC: float = 0.20      # realistic Li-ion DoD floor
MAX_SOC: float = 1.0