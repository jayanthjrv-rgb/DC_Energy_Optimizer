"""
Shared constants for the DC Energy Optimizer simulation.
All physical parameters, timezone offsets, and lookup tables live here.
"""

HOURS = list(range(24))

DCS = ["NY", "TX", "CA"]

DC_LABELS = {
    "NY": "New York",
    "TX": "Texas",
    "CA": "California",
}

DC_COLORS = {
    "NY": "#185FA5",
    "TX": "#3B6D11",
    "CA": "#993C1D",
}

# UTC offsets (negative = behind UTC)
TZ_OFFSETS = {
    "NY": 0,   # Eastern — display as UTC offset; simulation runs on UTC
    "TX": -1,  # Central
    "CA": -3,  # Pacific
}

# Geographic coordinates [lat, lon] for the map
DC_COORDS = {
    "NY": [40.71, -74.01],
    "TX": [30.27, -97.74],
    "CA": [37.77, -122.42],
}

# Hourly ambient temperatures (°C) — representative annual average profile
AMB_TEMPS = {
    "NY": [18,17,16,16,16,17,19,22,25,27,28,28,27,26,25,24,23,22,21,20,19,19,18,18],
    "TX": [24,23,22,21,21,22,25,29,33,36,38,39,38,37,35,33,31,29,27,26,25,24,24,24],
    "CA": [18,17,17,16,16,17,18,20,22,24,26,27,28,27,25,23,21,20,19,18,18,17,17,17],
}

# Time-of-day peak multipliers for price signal
# NY peaks in evening, TX at midday, CA late afternoon
TOD_PEAKS = {
    "NY": [0.80,0.70,0.70,0.65,0.65,0.70,0.85,1.00,1.10,1.10,1.05,1.00,
           0.95,0.90,0.90,0.95,1.10,1.30,1.40,1.35,1.20,1.10,0.95,0.85],
    "TX": [0.75,0.70,0.65,0.65,0.65,0.70,0.80,0.95,1.10,1.20,1.30,1.35,
           1.40,1.35,1.25,1.15,1.00,0.90,0.85,0.80,0.75,0.75,0.75,0.75],
    "CA": [0.70,0.65,0.65,0.60,0.60,0.65,0.75,0.90,1.00,1.05,1.10,1.10,
           1.00,0.95,0.90,1.05,1.20,1.35,1.40,1.35,1.20,1.05,0.90,0.80],
}

# Load decomposition fractions
IT_FRACTION  = 0.65
COOL_SHARE   = 0.30
AUX_FRACTION = 0.05

# Thermal safety threshold (°C)
T_SAFE = 27.0

# Battery parameters
ETA_CHARGE    = 0.95   # charging efficiency
ETA_DISCHARGE = 0.92   # discharging efficiency
SOC_MIN       = 0.10
SOC_MAX       = 0.95

# First-order thermal model coefficients  (T_room,t+1 = a*T_room,t + b*P_cool,t)
THERMAL_A = 0.92
THERMAL_B = 0.08

# Migration clamp: workload can shift ±40% of base at most
MIG_MAX_FRAC = 0.40

# Nash iteration count
NASH_ITERS = 4
