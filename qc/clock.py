"""GPS checks: logger clock against satellite time, and position against the install sheet."""
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import config
from .flags import Flag
from .util import distance_km, med

ROLLOVER = timedelta(weeks=1024)     # old receivers can report a date this far in the past


@dataclass
class Fix:
    logger: datetime
    gps: datetime
    lat: float
    lon: float
    alt: float = None


def checksum_ok(sentence):
    if not sentence.startswith("$") or "*" not in sentence:
        return False
    body, _, given = sentence[1:].rpartition("*")
    total = 0
    for char in body:
        total ^= ord(char)
    try:
        return total == int(given.strip()[:2], 16)
    except ValueError:
        return False


def degrees(value, hemisphere):
    """NMEA writes ddmm.mmmm; turn it into signed decimal degrees."""
    number = float(value)
    whole = int(number // 100)
    result = whole + (number - 100 * whole) / 60
    return -result if hemisphere in ("S", "W") else result


def read_fixes(path):
    """Valid fixes in file order. RMC gives date and time; GGA only adds altitude."""
    fixes, altitudes = [], {}
    with open(path, encoding="ascii", errors="replace") as handle:
        for line in handle:
            logger_text, _, sentence = line.strip().partition(",")
            if not checksum_ok(sentence):
                continue
            fields = sentence.split("*")[0].split(",")
            try:
                logger = datetime.strptime(logger_text, "%Y-%m-%d %H:%M:%S")
                if fields[0].endswith("RMC") and fields[2] == "A":
                    gps = datetime.strptime(fields[9] + fields[1][:6], "%d%m%y%H%M%S")
                    cycles = round((logger - gps) / ROLLOVER)
                    gps += cycles * ROLLOVER
                    fixes.append(Fix(logger, gps, degrees(fields[3], fields[4]),
                                     degrees(fields[5], fields[6])))
                elif fields[0].endswith("GGA") and fields[6] != "0":
                    altitudes[logger] = float(fields[9])
            except (ValueError, IndexError):
                continue
    for fix in fixes:
        fix.alt = altitudes.get(fix.logger)
    return fixes


def offset_segments(fixes):
    """Split the record into stretches where (logger - GPS) stays the same.

    A change only counts when three fixes in a row agree, so one odd sentence is ignored.
    """
    segments, pending = [], []
    for fix in fixes:
        offset = (fix.logger - fix.gps).total_seconds()
        if segments and abs(offset - segments[-1]["offset"]) <= config.CLOCK_SEGMENT_TOL_S:
            segments[-1]["fixes"].append((fix, offset))
            pending = []
            continue
        if pending and abs(offset - pending[-1][1]) > config.CLOCK_SEGMENT_TOL_S:
            pending = []
        pending.append((fix, offset))
        if len(pending) >= 3:
            segments.append({"offset": med(o for _, o in pending), "fixes": pending})
            pending = []
    for segment in segments:
        segment["offset"] = round(med(o for _, o in segment["fixes"]) / 60) * 60
    return segments


def find_switch(rows, begin, old, new):
    """Index of the first data row written under the new clock state."""
    change = timedelta(seconds=new["offset"] - old["offset"])
    last_old = old["fixes"][-1][0].gps
    first_new = new["fixes"][0][0].gps
    slack = timedelta(hours=2)
    # Best evidence: the data file itself jumps by about the same amount.
    for i in range(max(begin, 1), len(rows)):
        before = rows[i - 1].logger_time - timedelta(seconds=old["offset"])
        if before < last_old - slack:
            continue
        if before > first_new + slack:
            break
        jump = rows[i].logger_time - rows[i - 1].logger_time
        usual = timedelta(minutes=10)
        if abs(jump - usual - change) <= max(timedelta(minutes=20), abs(change) / 4):
            return i
    # Otherwise switch halfway between the last old fix and the first new one.
    middle = last_old + (first_new - last_old) / 2
    for i in range(begin, len(rows)):
        if rows[i].logger_time - timedelta(seconds=old["offset"]) > middle:
            return i
    return len(rows)


def to_grid(t, minutes):
    step = timedelta(minutes=minutes)
    base = datetime(t.year, t.month, t.day)
    return base + round((t - base) / step) * step


def apply_clock(station):
    """Set row.time to true UTC and return one flag for each stretch with a wrong clock."""
    segments = offset_segments(station.fixes)
    if not segments:
        return []
    starts = [0]
    for old, new in zip(segments, segments[1:]):
        starts.append(find_switch(station.rows, starts[-1], old, new))
    starts.append(len(station.rows))

    flags = []
    for segment, first, last in zip(segments, starts, starts[1:]):
        offset = segment["offset"]
        if abs(offset) < config.CLOCK_MIN_OFFSET_S or first >= last:
            continue
        rows = station.rows[first:last]
        for row in rows:
            row.time = to_grid(row.logger_time - timedelta(seconds=offset), station.interval)
        size = abs(offset) / 3600
        direction = "behind" if offset < 0 else "ahead of"
        verb = "add" if offset < 0 else "subtract"
        amount = f"{size:.0f} h" if abs(size - round(size)) < 0.02 else f"{abs(offset) / 60:.0f} min"
        flags.append(Flag(
            station.sid, "all", rows[0].time, rows[-1].time,
            f"logger clock {amount} {direction} UTC", "correct",
            f"{verb} {amount} to logger stamps {rows[0].logger_time:%d %b %H:%M} to "
            f"{rows[-1].logger_time:%d %b %H:%M}: {len(segment['fixes'])} GPS fixes show the "
            f"logger {amount} {direction} satellite time",
            code="clock", value=offset))
    return flags


def check_position(station):
    """Compare the install sheet with where the receiver says it is."""
    fixes = station.fixes
    if len(fixes) < 10 or station.lat is None or station.lon is None:
        return []
    lat, lon = med(f.lat for f in fixes), med(f.lon for f in fixes)
    start, end = station.times()[0], station.times()[-1]
    flags = []
    away = distance_km(lat, lon, station.lat, station.lon)
    if away > config.POSITION_TOL_KM:
        flags.append(Flag(
            station.sid, "metadata", start, end, f"sheet position wrong by {away:.1f} km", "correct",
            f"use {lat:.4f}, {lon:.4f} (median of {len(fixes)} GPS fixes) instead of the sheet's "
            f"{station.lat:.4f}, {station.lon:.4f}", code="position", value=away))
    heights = [f.alt for f in fixes if f.alt is not None]
    if heights and station.elevation is not None:
        height = med(heights)
        if abs(height - station.elevation) > config.ELEVATION_TOL_M:
            flags.append(Flag(
                station.sid, "metadata", start, end, "sheet elevation wrong", "correct",
                f"use {height:.0f} m (median GPS altitude) instead of the sheet's "
                f"{station.elevation:.0f} m", code="elevation", value=height - station.elevation))
    moved = [f for f in fixes if distance_km(f.lat, f.lon, lat, lon) > config.POSITION_TOL_KM]
    if 10 <= len(moved) < len(fixes) / 2:
        flags.append(Flag(
            station.sid, "metadata", moved[0].gps, moved[-1].gps, "station position moved", "exclude",
            f"{len(moved)} GPS fixes are more than {config.POSITION_TOL_KM:.0f} km from the usual "
            "position, so confirm where the station was", code="moved", value=len(moved)))
    return flags
