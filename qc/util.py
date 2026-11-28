"""Small helpers used by several checks."""
import math
from datetime import timedelta
from statistics import median


def med(values):
    values = [v for v in values if v is not None]
    return median(values) if values else None


def groups(times, max_gap):
    """Join sorted times into (start, end) blocks where neighbours are close together."""
    blocks = []
    for t in sorted(times):
        if blocks and t - blocks[-1][1] <= max_gap:
            blocks[-1][1] = t
        else:
            blocks.append([t, t])
    return [(a, b) for a, b in blocks]


def all_times(stations):
    return sorted(set().union(*(s.series for s in stations.values())))


def others_median(stations, sid, time, channel, minimum=3):
    """Median of the same channel at the other stations, if enough of them reported."""
    values = [s.get(time, channel) for key, s in stations.items() if key != sid]
    values = [v for v in values if v is not None]
    if len(values) < min(minimum, max(1, len(stations) - 1)):
        return None
    return median(values)


def by_day(times):
    days = {}
    for t in times:
        days.setdefault(t.date(), []).append(t)
    return days


def window(station, channel, start, end):
    """Readings in [start, end) stepping at the station's logging interval."""
    out, t = [], start
    while t < end:
        out.append(station.get(t, channel))
        t += station.step
    return out


def distance_km(lat1, lon1, lat2, lon2):
    rad = math.pi / 180
    x = (lon2 - lon1) * rad * math.cos((lat1 + lat2) / 2 * rad)
    y = (lat2 - lat1) * rad
    return 6371 * math.hypot(x, y)


def hours(delta: timedelta):
    return delta.total_seconds() / 3600


def stamp(t):
    return t.strftime("%d %b %H:%M")
