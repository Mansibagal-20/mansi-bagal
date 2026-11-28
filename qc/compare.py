"""Checks that compare a station with the rest of the network.

Each one looks for a change in the *relationship* between stations, because the
weather itself changes all the time but a healthy sensor keeps the same relationship.
"""
import math
from datetime import timedelta
from statistics import median

from . import config
from .flags import Flag
from .util import all_times, by_day, groups, med, others_median, stamp, window

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
UNIT_FACTORS = {3.6: "m/s", 1.852: "knots", 2.237: "mph read as m/s"}


# ---------------------------------------------------------------- pressure

def _pair_change(station, stations, split, before, after):
    """How much (station - other) changed at `split`, taking the middle over all others."""
    changes = []
    for key, other in stations.items():
        if key == station.sid:
            continue
        sides = []
        for start, end in ((split - before, split), (split, split + after)):
            mine = window(station, "pressure_hpa", start, end)
            theirs = window(other, "pressure_hpa", start, end)
            diffs = [a - b for a, b in zip(mine, theirs) if a is not None and b is not None]
            sides.append(median(diffs) if len(diffs) >= 3 else None)
        if None not in sides:
            changes.append(sides[1] - sides[0])
    return median(changes) if len(changes) >= 2 else None


def _single_reading_change(station, stations, before, after):
    """Change in (station - other) between two neighbouring readings, middle over all others."""
    changes = []
    for key, other in stations.items():
        values = [station.get(before, "pressure_hpa"), other.get(before, "pressure_hpa"),
                  station.get(after, "pressure_hpa"), other.get(after, "pressure_hpa")]
        if key != station.sid and None not in values:
            changes.append((values[2] - values[3]) - (values[0] - values[1]))
    return median(changes) if len(changes) >= 2 else 0.0


def find_pressure_steps(station, stations):
    """A swapped or knocked sensor moves between one reading and the next. Weather does not."""
    times = station.times()
    candidates = []
    for t in times[6:-6]:
        jump = _pair_change(station, stations, t, HOUR, HOUR)
        if jump is not None and abs(jump) >= config.PRESSURE_JUMP_HPA:
            candidates.append((abs(jump), jump, t))
    steps, tried = [], []
    for _, jump, t in sorted(candidates, reverse=True):
        if any(abs(t - u) < 2 * DAY for u in tried):
            continue
        tried.append(t)
        lasting = _pair_change(station, stations, t, 2 * DAY, 2 * DAY)
        if lasting is None or lasting * jump <= 0 or abs(lasting) < max(1.5, 0.7 * abs(jump)):
            continue            # weather: the difference goes back to normal
        # Several window positions see the same step; find the exact reading where it happens.
        i = times.index(t)
        near = times[max(i - 6, 0):i + 7]      # by position, so a data gap cannot empty it
        size, sharpest = max(
            (abs(_single_reading_change(station, stations, a, b)), b)
            for a, b in zip(near, near[1:]))
        if size >= max(config.PRESSURE_SHARP_HPA, 0.6 * abs(lasting)):
            steps.append(sharpest)
    return sorted(set(steps))


def _sea_level(station, t):
    p, temp = station.get(t, "pressure_hpa"), station.get(t, "temp_c")
    if p is None or temp is None or station.elevation is None:
        return None
    return p * math.exp(station.elevation / (29.27 * (temp + 273.15)))


def _sea_level_mismatch(stations, sid, times):
    out = []
    for t in times:
        mine = _sea_level(stations[sid], t)
        rest = [_sea_level(s, t) for k, s in stations.items() if k != sid]
        rest = [v for v in rest if v is not None]
        if mine is not None and len(rest) >= 2:
            out.append(mine - median(rest))
    return med(out)


def check_pressure(stations):
    flags = []
    heights = [s.elevation for s in stations.values() if s.elevation is not None]
    typical_height = med(heights)
    for sid, station in stations.items():
        times = station.times()
        steps = find_pressure_steps(station, stations)
        if not steps:
            mismatch = _sea_level_mismatch(stations, sid, times[::6])
            if mismatch is None or station.elevation is None:
                continue
            # Reducing to sea level gets less accurate for high stations, so allow more.
            allowed = config.PRESSURE_OFFSET_HPA + 8 * abs(station.elevation - typical_height) / 1000
            if abs(mismatch) > allowed:
                flags.append(Flag(
                    sid, "pressure_hpa", times[0], times[-1], "pressure offset all period", "exclude",
                    f"reduced to sea level it sits {mismatch:+.1f} hPa from the network, so check "
                    "the sensor and the sheet elevation", code="pressure_offset", value=mismatch))
            continue

        edges = [times[0]] + steps + [times[-1] + station.step]
        segments = [[t for t in times if a <= t < b] for a, b in zip(edges, edges[1:])]
        mismatch = [_sea_level_mismatch(stations, sid, seg[::3]) for seg in segments]
        usable = [i for i, m in enumerate(mismatch) if m is not None]
        if usable:
            good = min(usable, key=lambda i: abs(mismatch[i]))
        else:
            good = max(range(len(segments)), key=lambda i: len(segments[i]))

        # Size of the offset, measured pair by pair so weather cancels out.
        for i, segment in enumerate(segments):
            if i == good or not segment:
                continue
            shifts = []
            for key, other in stations.items():
                if key == sid:
                    continue
                level = []
                for part in (segments[good], segment):
                    diffs = [station.get(t, "pressure_hpa") - other.get(t, "pressure_hpa")
                             for t in part if station.get(t, "pressure_hpa") is not None
                             and other.get(t, "pressure_hpa") is not None]
                    level.append(med(diffs))
                if None not in level:
                    shifts.append(level[1] - level[0])
            offset = med(shifts)
            if offset is None or abs(offset) < 1.5:
                continue
            verb = "subtract" if offset > 0 else "add"
            flags.append(Flag(
                sid, "pressure_hpa", segment[0], segment[-1],
                f"pressure step of {offset:+.1f} hPa", "correct",
                f"{verb} {abs(offset):.1f} hPa: the gap to all other stations changed suddenly at "
                f"{stamp(steps[max(i - 1, 0)])} and stayed changed",
                code="pressure_step", value=offset))
    return flags


# ---------------------------------------------------------------- wind

def check_wind_scale(stations):
    flags = []
    for sid, station in stations.items():
        reference = {t: others_median(stations, sid, t, "wind_kmh") for t in station.times()}
        days, logs = [], []
        for day, times in by_day(station.times()).items():
            pairs = [(station.get(t, "wind_kmh"), reference[t]) for t in times]
            pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
            theirs = sum(b for _, b in pairs)
            if len(pairs) >= 72 and theirs > 0:
                days.append(day)
                logs.append(math.log(max(sum(a for a, _ in pairs) / theirs, 0.01)))
        n, k = len(logs), config.WIND_MIN_DAYS
        if n < 2 * k:
            continue
        split = max(range(k, n - k + 1),
                    key=lambda i: abs(median(logs[i:]) - median(logs[:i])))
        before, after = median(logs[:split]), median(logs[split:])
        if abs(before - after) < math.log(config.WIND_FACTOR_MIN):
            continue
        middle = (before + after) / 2
        clean_before = sum((v > middle) == (before > middle) for v in logs[:split]) / split
        clean_after = sum((v > middle) == (after > middle) for v in logs[split:]) / (n - split)
        if min(clean_before, clean_after) < 0.8:
            continue

        # Find the ten-minute reading where one level hands over to the other.
        near = [t for t in station.times() if abs((t.date() - days[split]).days) <= 4
                and station.get(t, "wind_kmh") is not None and (reference[t] or 0) >= 3]
        if not near:
            continue
        ratio = [math.log((station.get(t, "wind_kmh") + 0.3) / (reference[t] + 0.3)) for t in near]
        cost_before = [min(abs(r - before), 1.5) for r in ratio]
        cost_after = [min(abs(r - after), 1.5) for r in ratio]
        total, best, change = sum(cost_after), float("inf"), near[0]
        for i, t in enumerate(near):
            if total < best:
                best, change = total, t
            total += cost_before[i] - cost_after[i]

        later_is_wrong = abs(after) > abs(before)
        factor = math.exp(before - after) if later_is_wrong else math.exp(after - before)
        wrong = [t for t in station.times() if (t >= change) == later_is_wrong]
        unit = next((u for u in UNIT_FACTORS if abs(factor / u - 1) <= 0.10), None)
        if unit:
            action, issue = "correct", "wind reported in the wrong unit"
            note = (f"multiply by {unit} (looks like {UNIT_FACTORS[unit]}): against the other "
                    f"stations it changed by a factor of {factor:.1f} at {stamp(change)}")
        else:
            action, issue = "exclude", "wind speed scale changed"
            note = (f"against the other stations it changed by a factor of {factor:.1f} at "
                    f"{stamp(change)}, which matches no unit conversion")
        flags.append(Flag(sid, "wind_kmh", wrong[0], wrong[-1], issue, action, note,
                          code="wind_scale", value=factor))
        station.mask("wind_kmh", wrong[0], wrong[-1])
    return flags


# ---------------------------------------------------------------- temperature

def _daily_temperature(stations, sid):
    """Per day: (date, sunny-minus-night excess, sunny difference, whole-day difference)."""
    station, out = stations[sid], []
    for day, times in by_day(station.times()).items():
        sunny, night, every = [], [], []
        for t in times:
            mine, rest = station.get(t, "temp_c"), others_median(stations, sid, t, "temp_c")
            if mine is None or rest is None:
                continue
            every.append(mine - rest)
            light = station.get(t, "ghi_wm2")
            if light is not None and light > config.SUNNY_WM2:
                sunny.append(mine - rest)
            elif light == 0:
                night.append(mine - rest)
        if len(sunny) >= 12 and len(night) >= 12:
            out.append((day, median(sunny) - median(night), median(sunny), median(every)))
    return out


def check_sun_bias(stations):
    """A sensor that has started to read warm only when the sun is on it."""
    flags = []
    for sid, station in stations.items():
        daily = _daily_temperature(stations, sid)
        if len(daily) < 12:
            continue
        excess = [d[1] for d in daily]
        mean = lambda v: sum(v) / len(v)
        split = max(range(7, len(daily) - 4),
                    key=lambda i: mean(excess[i:]) - mean(excess[:i]))
        early, late = excess[:split], excess[split:]
        high = sorted(early)[int(0.8 * (len(early) - 1))]
        warmer_in_sun = median(d[2] for d in daily[split:]) - median(d[2] for d in daily[:split])
        if (mean(late) - mean(early) < config.SUN_BIAS_SHIFT_C
                or sum(v > high for v in late) / len(late) < 0.8 or warmer_in_sun < 1.0):
            continue

        # Walk back from the clearest point to the first day it stays raised.
        limit = median(early) + config.SUN_BIAS_ONSET_C
        onset = split
        while onset > 0 and median(excess[onset - 1:onset + 4]) > limit:
            onset -= 1
        while onset < split and excess[onset] <= limit:
            onset += 1
        start_day = daily[onset][0]
        times = [t for t in station.times() if t.date() >= start_day]
        recent = median(d[2] for d in daily[-5:])
        usual = median(d[2] for d in daily[:onset]) if onset else 0.0
        flags.append(Flag(
            sid, "temp_c", times[0], times[-1], "reads warm in sunshine", "exclude",
            f"in strong sun it runs {recent - usual:+.1f} C above its usual gap to the network "
            f"(last 5 sunny days) while nights are unchanged; daytime values are not usable",
            code="sun_bias", value=recent - usual))
        for t in times:
            if (station.get(t, "ghi_wm2") or 0) > 100:
                station.mask("temp_c", t, t)
    return flags


def check_temperature_step(stations):
    """A whole-day shift against the network that appears and stays."""
    flags = []
    for sid, station in stations.items():
        daily = _daily_temperature(stations, sid)
        values = [d[3] for d in daily]
        if len(values) < 12:
            continue
        split = max(range(5, len(values) - 4),
                    key=lambda i: abs(median(values[i:]) - median(values[:i])))
        before, after = median(values[:split]), median(values[split:])
        if abs(after - before) < config.TEMP_STEP_C:
            continue
        middle = (before + after) / 2
        if sum((v > middle) == (after > middle) for v in values[split:]) / len(values[split:]) < 0.9:
            continue
        times = [t for t in station.times() if t.date() >= daily[split][0]]
        flags.append(Flag(
            sid, "temp_c", times[0], times[-1], "temperature offset appeared", "exclude",
            f"daily gap to the network moved from {before:+.1f} C to {after:+.1f} C and stayed",
            code="temp_step", value=after - before))
        station.mask("temp_c", times[0], times[-1])
    return flags


# ---------------------------------------------------------------- rain

def check_rain(stations):
    flags = []
    for sid, station in stations.items():
        times = station.times()
        others = [s for k, s in stations.items() if k != sid]
        if len(others) < 2:
            continue
        tips = [t for t in times if (station.get(t, "rain_mm") or 0) > 0]
        edges = [times[0]] + tips + [times[-1]]
        covered = []
        for a, b in zip(edges, edges[1:]):
            if b - a < 2 * DAY:
                continue
            inside = [t for t in times if a < t < b]
            reported = sum(station.get(t, "rain_mm") is not None for t in inside)
            if reported < 0.8 * len(inside):
                continue        # blank readings are not the same as a gauge reading zero
            per_day = {}
            for day, day_times in by_day(inside).items():
                per_day[day] = median(sum(o.get(t, "rain_mm") or 0 for t in day_times)
                                      for o in others)
            total = median(sum(o.get(t, "rain_mm") or 0 for t in inside) for o in others)
            wet = sorted(d for d, mm in per_day.items() if mm >= 1.0)
            if total < config.RAIN_MISSED_MM or len(wet) < 2:
                continue
            start = next((t for t in inside if t.date() == wet[0]
                          and sum((o.get(t, "rain_mm") or 0) > 0 for o in others) >= 2), None)
            if start is None:
                start = next(t for t in inside if t.date() == wet[0])
            # A cleared blockage often empties the funnel all at once.
            released, end = 0.0, inside[-1]
            t = b
            while t in station.series and (station.get(t, "rain_mm") or 0) >= config.RAIN_DUMP_MM:
                released += station.get(t, "rain_mm")
                end = t
                t += station.step
            note = (f"recorded nothing from {stamp(start)} while the other stations collected a "
                    f"median {total:.0f} mm")
            if released:
                note += f", then released {released:.1f} mm between {stamp(b)} and {stamp(end)}"
            flags.append(Flag(sid, "rain_mm", start, end, "rain gauge blocked", "exclude", note,
                              code="rain_blocked", value=total))
            covered.append((start, end))
            station.mask("rain_mm", start, end)

        bursts = []
        for t in tips:
            if (station.get(t, "rain_mm") or 0) < config.RAIN_DUMP_MM:
                continue
            near = [median(sum(o.get(t + k * station.step, "rain_mm") or 0
                               for k in range(-36, 37)) for o in others)]
            if near[0] < 1.0 and not any(a <= t <= b for a, b in covered):
                bursts.append(t)
        for start, end in groups(bursts, HOUR):
            mm = sum(station.get(t, "rain_mm") or 0 for t in bursts if start <= t <= end)
            flags.append(Flag(sid, "rain_mm", start, end, "rain with no rain nearby", "exclude",
                              f"{mm:.1f} mm in minutes while the other stations stayed dry",
                              code="rain_burst", value=mm))
            station.mask("rain_mm", start, end)
    return flags


# ---------------------------------------------------------------- sunlight and clock

def sun_elevation(t, lat, lon):
    """Rough solar elevation in degrees (good to about a degree, enough to know it is night)."""
    n = t.timetuple().tm_yday
    declination = math.radians(-23.44) * math.cos(2 * math.pi * (n + 10) / 365)
    b = 2 * math.pi * (n - 81) / 364
    eot = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)   # minutes
    solar_hours = t.hour + t.minute / 60 + lon / 15 + eot / 60
    angle = math.radians(15 * (solar_hours - 12))
    lat = math.radians(lat)
    s = (math.sin(lat) * math.sin(declination)
         + math.cos(lat) * math.cos(declination) * math.cos(angle))
    return math.degrees(math.asin(max(-1, min(1, s))))


def check_night_light(stations):
    flags = []
    for sid, station in stations.items():
        if station.lat is None or station.lon is None:
            continue
        lit = [t for t in station.times() if (station.get(t, "ghi_wm2") or 0) > 20
               and sun_elevation(t - station.step / 2, station.lat, station.lon) < -8]
        for start, end in groups(lit, DAY * 1.5):
            count = sum(start <= t <= end for t in lit)
            if count >= 6:
                flags.append(Flag(
                    sid, "ghi_wm2", start, end, "sunlight recorded at night", "exclude",
                    f"{count} readings above 20 W/m2 with the sun well below the horizon: check "
                    "the clock or the sensor", code="night_light", value=count))
                station.mask("ghi_wm2", start, end)
    return flags


def check_dim_sensor(stations):
    flags = []
    for sid, station in stations.items():
        dim = []
        for day, times in by_day(station.times()).items():
            pairs = [(station.get(t, "ghi_wm2"), others_median(stations, sid, t, "ghi_wm2"))
                     for t in times]
            pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
            theirs = sum(b for _, b in pairs)
            if len(pairs) >= 100 and theirs > 0 and sum(a for a, _ in pairs) / theirs < config.DIM_SUN_RATIO:
                dim.append(day)
        run = []
        for day in dim + [None]:
            if run and (day is None or (day - run[-1]).days > 1):
                if len(run) >= config.DIM_SUN_DAYS:
                    times = [t for t in station.times() if run[0] <= t.date() <= run[-1]]
                    flags.append(Flag(
                        sid, "ghi_wm2", times[0], times[-1], "sunlight sensor reading low", "exclude",
                        f"under {config.DIM_SUN_RATIO:.0%} of the network for {len(run)} days in a "
                        "row: shaded, dirty or snow covered", code="dim", value=len(run)))
                    station.mask("ghi_wm2", times[0], times[-1])
                run = []
            if day is not None:
                run.append(day)
    return flags


def _correlation(pairs):
    n = len(pairs)
    mx, my = sum(p[0] for p in pairs) / n, sum(p[1] for p in pairs) / n
    sx = sum((p[0] - mx) ** 2 for p in pairs)
    sy = sum((p[1] - my) ** 2 for p in pairs)
    if sx == 0 or sy == 0:
        return 0.0
    return sum((p[0] - mx) * (p[1] - my) for p in pairs) / math.sqrt(sx * sy)


def check_clock_from_sunlight(stations):
    """Backup for stations with no usable GPS: does its sunshine arrive at the wrong time?"""
    flags = []
    reference = {}
    for t in all_times(stations):
        values = [s.get(t, "ghi_wm2") for s in stations.values() if len(s.fixes) >= 10]
        values = [v for v in values if v is not None]
        if values:
            reference[t] = median(values)
    for sid, station in stations.items():
        if len(station.fixes) >= 10 or not reference:
            continue
        lags = []
        for day, times in by_day(station.times()).items():
            best = (0.0, 0)
            for lag in range(-72, 73):
                shift = lag * station.step
                pairs = [(station.get(t, "ghi_wm2"), reference.get(t + shift)) for t in times]
                pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
                if len(pairs) >= 100:
                    score = _correlation(pairs)
                    if score > best[0]:
                        best = (score, lag)
            if best[0] > 0.9:
                lags.append((day, best[1] * station.interval))
        shifted = [(d, m) for d, m in lags if abs(m) >= 60]
        if len(shifted) >= 3:
            typical = median(m for _, m in shifted)
            days = [d for d, m in shifted if abs(m - typical) <= 30]
            if len(days) >= 3:
                times = [t for t in station.times() if days[0] <= t.date() <= days[-1]]
                verb = "add" if typical > 0 else "subtract"
                flags.append(Flag(
                    sid, "all", times[0], times[-1], "clock offset suspected", "correct",
                    f"{verb} about {abs(typical):.0f} min: on {len(days)} clear days its sunlight "
                    "lines up with the network only after that shift (no GPS to confirm)",
                    code="clock_sun", value=typical))
    return flags
