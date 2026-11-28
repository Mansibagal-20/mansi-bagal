"""Checks that need only one station's own file."""
from datetime import timedelta

from . import config
from .flags import Flag
from .util import groups, med, hours

NAMES = {"temp_c": "temperature", "rh_pct": "humidity", "pressure_hpa": "pressure",
         "wind_kmh": "wind speed", "wind_dir_deg": "wind direction",
         "rain_mm": "rain", "ghi_wm2": "sunlight"}


def build_series(station):
    """Make one value per true timestamp, flagging repeated rows on the way."""
    station.series, repeats, conflicts = {}, [], []
    for row in station.rows:
        if row.time not in station.series:
            station.series[row.time] = row.values
        elif station.series[row.time] == row.values:
            repeats.append(row.time)
        else:
            conflicts.append(row.time)

    flags = []
    for start, end in groups(repeats, station.step):
        count = sum(start <= t <= end for t in repeats)
        flags.append(Flag(
            station.sid, "all", start, end, "readings sent twice", "correct",
            f"keep one copy: {count} rows appear a second time with identical values",
            code="duplicate", value=count))
    for start, end in groups(conflicts, station.step):
        count = sum(start <= t <= end for t in conflicts)
        flags.append(Flag(
            station.sid, "all", start, end, "two different readings per time", "exclude",
            f"{count} timestamps carry conflicting values and the file cannot say which is right",
            code="conflict", value=count))
        station.mask("all", start, end)
    return flags


def check_gaps(station, network_start, network_end):
    times = station.times()
    step = station.step
    edges = [(network_start - step, times[0])] + list(zip(times, times[1:])) \
        + [(times[-1], network_end + step)]
    flags = []
    for before, after in edges:
        missing = int((after - before) / step) - 1
        if missing >= config.GAP_MIN_ROWS:
            start, end = before + step, after - step
            flags.append(Flag(
                station.sid, "all", start, end, "no data received", "exclude",
                f"{missing} readings ({hours(end - start + step):.1f} h) are absent, so do not "
                "treat days in this window as complete", code="gap", value=missing))
    return flags


def check_missing_values(station):
    flags = []
    for channel in config.CHANNELS:
        blank = [t for t, v in station.series.items() if v.get(channel) is None]
        for start, end in groups(blank, station.step):
            count = sum(start <= t <= end for t in blank)
            if count >= 3:
                flags.append(Flag(
                    station.sid, channel, start, end, f"{NAMES[channel]} blank", "exclude",
                    f"{count} readings are empty or not numbers", code="blank", value=count))
    return flags


def check_limits(station):
    """Impossible values. Nearby ones are reported together."""
    flags = []
    for channel, (low, high) in config.LIMITS.items():
        bad = {t: v[channel] for t, v in station.series.items()
               if v.get(channel) is not None and not low <= v[channel] <= high}
        # Saturated humidity sensors hover around the limit, so join them more generously.
        gap = timedelta(hours=6) if channel == "rh_pct" else station.step * 2
        for start, end in groups(bad, gap):
            inside = [bad[t] for t in bad if start <= t <= end]
            worst = max(inside, key=lambda v: max(low - v, v - high))
            if channel == "rh_pct" and worst > high:
                issue = "humidity stuck above 100%"
                note = (f"{len(inside)} readings between {min(inside):.0f}% and {max(inside):.0f}% "
                        "in this window, which air cannot do")
            else:
                issue = f"impossible {NAMES[channel]}"
                shown = ", ".join(f"{v:g}" for v in sorted(set(inside))[:3])
                note = f"{len(inside)} reading(s) of {shown}, outside {low:g} to {high:g}"
            flags.append(Flag(station.sid, channel, start, end, issue, "exclude", note,
                              code="limit", value=worst))
            station.mask(channel, start, end)
    return flags


def check_spikes(station):
    """One reading that jumps away from both neighbours and comes straight back."""
    jumps = {"temp_c": 8.0, "pressure_hpa": 5.0, "rh_pct": 40.0}
    times = station.times()
    flags = []
    for channel, limit in jumps.items():
        for a, b, c in zip(times, times[1:], times[2:]):
            x, y, z = (station.get(t, channel) for t in (a, b, c))
            if None in (x, y, z):
                continue
            if (y - x) * (y - z) > 0 and min(abs(y - x), abs(y - z)) > limit:
                flags.append(Flag(
                    station.sid, channel, b, b, f"{NAMES[channel]} spike", "exclude",
                    f"{y:g} sits between {x:g} and {z:g} ten minutes either side",
                    code="spike", value=y))
                station.mask(channel, b, b)
    return flags


def check_flatlines(station):
    flags = []
    times = station.times()
    for channel, needed in config.FLAT_ROWS.items():
        i = 0
        while i < len(times):
            value = station.get(times[i], channel)
            j = i
            while (j + 1 < len(times) and times[j + 1] - times[j] == station.step
                   and station.get(times[j + 1], channel) == value):
                j += 1
            count = j - i + 1
            # Calm nights give long runs of zero wind, and nights give zero sunlight.
            harmless = value is None or (channel in ("wind_kmh", "ghi_wm2", "wind_dir_deg")
                                         and value == 0)
            if count >= needed and not harmless:
                start, end = times[i], times[j]
                span = hours(end - start + station.step)
                flags.append(Flag(
                    station.sid, channel, start, end, f"{NAMES[channel]} frozen", "exclude",
                    f"exactly {value:g} for {count} readings in a row ({span:.0f} h)",
                    code="flat", value=count))
                station.mask(channel, start, end)
            i = j + 1
    return flags


def check_saturation(station, stations):
    """Humidity pinned near 100% while the other stations are dry."""
    stuck = [t for t in station.times() if (station.get(t, "rh_pct") or 0) >= 99]
    flags = []
    for start, end in groups(stuck, station.step * 3):
        if hours(end - start) < 12:
            continue
        others = [s.get(t, "rh_pct") for t in stuck if start <= t <= end
                  for k, s in stations.items() if k != station.sid]
        typical = med(others)
        if typical is not None and typical < 70:
            flags.append(Flag(
                station.sid, "rh_pct", start, end, "humidity stuck near 100%", "exclude",
                f"at 99% or more for {hours(end - start):.0f} h while other stations had a median "
                f"of {typical:.0f}%", code="saturated", value=typical))
            station.mask("rh_pct", start, end)
    return flags
