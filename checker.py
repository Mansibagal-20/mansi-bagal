"""Weather network checker.

    python checker.py PACK_FOLDER

Reads the data pack and writes flags.csv into the folder you run it from.
Needs Python 3.9 or newer and nothing else.
"""
import os
import sys
from statistics import median_high, median_low

from qc import basic, clock, compare, keep, loader
from qc.flags import write_flags


def add_log_notes(flags, notes):
    """Quote a volunteer note written near a problem. Evidence only, never a trigger."""
    for flag in flags:
        if flag.action == "keep" or flag.channel == "metadata":
            continue
        # Slow faults can show up days after whatever caused them.
        lookback = 14 if flag.code == "sun_bias" else 2
        near = []
        for day, sid, text in notes:
            if sid != flag.station_id or text.lower().startswith("routine"):
                continue
            from_start = (flag.start.date() - day).days
            from_end = abs((flag.end.date() - day).days)
            if -2 <= from_start <= lookback or from_end <= 1:
                near.append((min(abs(from_start), from_end), day, text))
        if near:
            _, day, text = min(near)
            flag.note += f" (log {day:%d %b}: {text.split('.')[0].strip()})"


def run(pack):
    stations = loader.load_pack(pack)
    flags = []

    # 1. Put every station on true UTC first, so later comparisons line up.
    for station in stations.values():
        if station.gps_path:
            station.fixes = clock.read_fixes(station.gps_path)
        flags += clock.apply_clock(station)
        flags += basic.build_series(station)
        if station.bad_lines:
            print(f"warning: {station.sid} had {station.bad_lines} unreadable lines")

    # 2. Checks inside one station. These also hide bad values from later steps.
    # The middle start and end, so one station with a wild clock does not define the period.
    start = median_low(s.times()[0] for s in stations.values())
    end = median_high(s.times()[-1] for s in stations.values())
    for station in stations.values():
        flags += clock.check_position(station)
        flags += basic.check_gaps(station, start, end)
        flags += basic.check_missing_values(station)
        flags += basic.check_limits(station)
        flags += basic.check_spikes(station)
        flags += basic.check_flatlines(station)
    for station in stations.values():
        flags += basic.check_saturation(station, stations)

    # 3. Checks against the rest of the network.
    flags += compare.check_clock_from_sunlight(stations)
    flags += compare.check_night_light(stations)
    flags += compare.check_pressure(stations)
    flags += compare.check_wind_scale(stations)
    flags += compare.check_temperature_step(stations)
    flags += compare.check_sun_bias(stations)
    flags += compare.check_rain(stations)
    flags += compare.check_dim_sensor(stations)

    # 4. Odd but real.
    flags += keep.check_cold_fronts(stations)
    flags += keep.check_warm_winds(stations)

    add_log_notes(flags, loader.load_log(pack))
    return flags, stations


def main(argv):
    if len(argv) != 2:
        print("usage: python checker.py PACK_FOLDER")
        return 2
    flags, stations = run(argv[1])
    ordered = write_flags(flags, os.path.join(os.getcwd(), "flags.csv"))
    counts = {a: sum(f.action == a for f in ordered) for a in ("exclude", "correct", "keep")}
    print(f"checked {len(stations)} stations, wrote {len(ordered)} rows to flags.csv "
          f"({counts['exclude']} exclude, {counts['correct']} correct, {counts['keep']} keep)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
