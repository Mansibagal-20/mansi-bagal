"""Read a data pack. Bad lines are counted and skipped, never allowed to crash the run."""
import csv
import math
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import config

DATA_TIME_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S",
                     "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S")


@dataclass
class Row:
    logger_time: datetime      # what the file says
    time: datetime             # best estimate of true UTC (set by the clock check)
    values: dict               # channel -> float or None


@dataclass
class Station:
    sid: str
    name: str = ""
    lat: float = None
    lon: float = None
    elevation: float = None
    interval: int = 10         # minutes
    rows: list = field(default_factory=list)
    gps_path: str = None
    fixes: list = field(default_factory=list)
    series: dict = field(default_factory=dict)     # true time -> values
    masked: dict = field(default_factory=dict)     # channel -> set of bad times
    bad_lines: int = 0

    @property
    def step(self):
        return timedelta(minutes=self.interval)

    def times(self):
        return sorted(self.series)

    def get(self, time, channel):
        """A reading that is present and has not been rejected by an earlier check."""
        values = self.series.get(time)
        if values is None or time in self.masked.get(channel, ()):
            return None
        return values.get(channel)

    def mask(self, channel, start, end):
        channels = config.CHANNELS if channel == "all" else [channel]
        for name in channels:
            bad = self.masked.setdefault(name, set())
            bad.update(t for t in self.series if start <= t <= end)


def to_float(text):
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def parse_time(text):
    for fmt in DATA_TIME_FORMATS:
        try:
            return datetime.strptime(text.strip(), fmt)
        except (ValueError, AttributeError):
            continue
    return None


def read_rows(path, station):
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as handle:
        for record in csv.DictReader(handle):
            when = parse_time(record.get("timestamp_utc"))
            if when is None:
                station.bad_lines += 1
                continue
            values = {name: to_float(record.get(name)) for name in config.CHANNELS}
            station.rows.append(Row(when, when, values))


def load_pack(folder):
    data_dir = os.path.join(folder, "data")
    if not os.path.isdir(data_dir):
        raise SystemExit(f"error: {folder!r} has no data/ folder, is this the pack folder?")

    sheet = {}
    sheet_path = os.path.join(folder, "stations.csv")
    if os.path.isfile(sheet_path):
        with open(sheet_path, newline="", encoding="utf-8-sig", errors="replace") as handle:
            for record in csv.DictReader(handle):
                sheet[record.get("station_id", "").strip()] = record

    stations = {}
    for filename in sorted(os.listdir(data_dir)):
        if not filename.lower().endswith(".csv"):
            continue
        sid = filename[:-4]
        info = sheet.get(sid, {})
        station = Station(
            sid=sid,
            name=info.get("name", sid),
            lat=to_float(info.get("lat")),
            lon=to_float(info.get("lon")),
            elevation=to_float(info.get("elevation_m")),
            interval=int(to_float(info.get("logger_interval_min")) or 10),
        )
        read_rows(os.path.join(data_dir, filename), station)
        if not station.rows:
            print(f"warning: {filename} has no readable rows, skipped")
            continue
        gps_path = os.path.join(folder, "gps", sid + ".nmea")
        station.gps_path = gps_path if os.path.isfile(gps_path) else None
        stations[sid] = station

    if not stations:
        raise SystemExit("error: no station data found")
    return stations


def load_log(folder):
    """Volunteer notes as (date, station_id, text). The checker only quotes them."""
    path = os.path.join(folder, "maintenance_log.md")
    notes = []
    if not os.path.isfile(path):
        return notes
    pattern = re.compile(r"^\W*(\d{4}-\d{2}-\d{2})\s+(\S+)\s+(.*)$")
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            match = pattern.match(line.strip())
            if match:
                try:
                    day = datetime.strptime(match.group(1), "%Y-%m-%d").date()
                except ValueError:
                    continue
                notes.append((day, match.group(2), match.group(3).strip()))
    return notes
