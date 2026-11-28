"""All thresholds in one place, so they can be argued about without reading the code.

"Longest natural" notes come from looking at the first pack; they are the reason
a number is where it is.
"""

CHANNELS = ["temp_c", "rh_pct", "pressure_hpa", "wind_kmh",
            "wind_dir_deg", "rain_mm", "ghi_wm2"]

# Values outside these limits cannot be real weather for this kind of station.
# -40 and 85 are common "sensor not answering" codes, so the limits sit inside them.
LIMITS = {
    "temp_c": (-39.0, 55.0),
    "rh_pct": (0.0, 100.5),
    "pressure_hpa": (500.0, 1100.0),
    "wind_kmh": (0.0, 200.0),
    "wind_dir_deg": (0.0, 360.0),
    "rain_mm": (0.0, 30.0),
    "ghi_wm2": (-5.0, 1400.0),
}

# Number of identical readings in a row before a sensor counts as frozen.
# Longest natural runs seen: temp 8, pressure 10, wind 5, wind direction 4.
FLAT_ROWS = {"temp_c": 18, "pressure_hpa": 36, "wind_kmh": 18,
             "wind_dir_deg": 36, "ghi_wm2": 18}

CLOCK_MIN_OFFSET_S = 300        # smaller than half a logging interval is harmless
CLOCK_SEGMENT_TOL_S = 90        # GPS offsets closer than this are the same clock state
POSITION_TOL_KM = 1.0
ELEVATION_TOL_M = 50.0
GAP_MIN_ROWS = 6                # report gaps of one hour or more

PRESSURE_JUMP_HPA = 2.0         # sudden change against every other station
PRESSURE_SHARP_HPA = 1.5        # ...and this much of it between two neighbouring readings
PRESSURE_OFFSET_HPA = 10.0      # constant sea-level mismatch worth a site check

WIND_FACTOR_MIN = 1.8           # daily wind ratio must change by at least this much
WIND_MIN_DAYS = 5

SUNNY_WM2 = 400.0
SUN_BIAS_SHIFT_C = 1.8          # change in (sunny minus night) temperature difference
SUN_BIAS_ONSET_C = 1.0
TEMP_STEP_C = 4.0               # whole-day offset against the network

RAIN_MISSED_MM = 15.0           # neighbours' total while this gauge stayed at zero.
                                # 8 mm was tried first and called ordinary patchy rain a fault.
RAIN_DUMP_MM = 5.0              # in 10 minutes with dry neighbours

DIM_SUN_RATIO = 0.6
DIM_SUN_DAYS = 5

FRONT_DROP_C = 6.0              # one-hour fall that deserves a "keep"
FRONT_NEIGHBOUR_DROP_C = 4.0
WARM_WIND_RESIDUAL_C = 5.0
WARM_WIND_KMH = 20.0
