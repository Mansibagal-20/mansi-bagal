"""Things that look like faults but are weather. Saying "keep" stops someone deleting them."""
from datetime import timedelta
from statistics import median

from . import config
from .flags import Flag
from .util import groups, others_median

HOUR = timedelta(hours=1)


def _hour_change(station, t):
    now, then = station.get(t, "temp_c"), station.get(t - HOUR, "temp_c")
    return None if now is None or then is None else now - then


def check_cold_fronts(stations):
    flags = []
    for sid, station in stations.items():
        falls = [t for t in station.times()
                 if (_hour_change(station, t) or 0) <= -config.FRONT_DROP_C]
        for start, end in groups(falls, 6 * HOUR):
            partners = []
            for key, other in stations.items():
                if key == sid:
                    continue
                t = start - 4 * HOUR
                while t <= end + 4 * HOUR:
                    if (_hour_change(other, t) or 0) <= -config.FRONT_NEIGHBOUR_DROP_C:
                        partners.append(key)
                        break
                    t += other.step
            if len(partners) >= 3:
                worst = min(_hour_change(station, t) for t in falls if start <= t <= end)
                flags.append(Flag(
                    sid, "temp_c", start - HOUR, end, "sharp fall seen across network", "keep",
                    f"fell {-worst:.1f} C within an hour, and {len(partners)} other stations "
                    "fell sharply within 4 h", code="front", value=worst))
    return flags


def check_warm_winds(stations):
    flags = []
    for sid, station in stations.items():
        warm = {}
        for t in station.times():
            mine, rest = station.get(t, "temp_c"), others_median(stations, sid, t, "temp_c")
            if mine is not None and rest is not None and mine - rest >= config.WARM_WIND_RESIDUAL_C:
                warm[t] = mine - rest
        for start, end in groups(warm, timedelta(minutes=30)):
            if end - start < HOUR:
                continue
            winds = [station.get(t, "wind_kmh") for t in warm if start <= t <= end]
            winds = [w for w in winds if w is not None]
            if winds and median(winds) >= config.WARM_WIND_KMH:
                peak = max(v for t, v in warm.items() if start <= t <= end)
                flags.append(Flag(
                    sid, "temp_c", start, end, "warm spell with strong wind", "keep",
                    f"up to {peak:.1f} C above the network with wind around {median(winds):.0f} "
                    "km/h, the pattern of a downslope wind rather than a sensor fault",
                    code="warm_wind", value=peak))
    return flags
