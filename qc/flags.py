"""The Flag record and the flags.csv writer."""
import csv
from dataclasses import dataclass
from datetime import datetime

COLUMNS = ["station_id", "channel", "start_utc", "end_utc", "issue", "action", "note"]
TIME_FORMAT = "%Y-%m-%d %H:%M"


@dataclass
class Flag:
    station_id: str
    channel: str
    start: datetime
    end: datetime
    issue: str
    action: str          # exclude, correct or keep
    note: str
    code: str = ""       # short machine name of the check (not written to the csv)
    value: float = 0.0   # size of the problem, used by tests and the report

    def row(self):
        return [self.station_id, self.channel,
                self.start.strftime(TIME_FORMAT), self.end.strftime(TIME_FORMAT),
                self.issue, self.action, self.note]


def write_flags(flags, path):
    ordered = sorted(flags, key=lambda f: (f.station_id, f.start, f.channel, f.issue))
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(f.row() for f in ordered)
    return ordered
