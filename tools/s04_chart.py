"""Redraw the one chart in report.html from the data.

    python tools/s04_chart.py PACK_FOLDER [STATION_ID]
"""
import os
import re
import sys
from datetime import date
from statistics import median

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from qc import basic, clock, loader                  # noqa: E402
from qc.util import by_day, others_median            # noqa: E402

REPAINT, LEFT_OUT = date(2025, 3, 15), date(2025, 3, 28)


def daily_differences(pack, sid):
    stations = loader.load_pack(pack)
    for station in stations.values():
        station.fixes = clock.read_fixes(station.gps_path) if station.gps_path else []
        clock.apply_clock(station)
        basic.build_series(station)
        basic.check_limits(station)
        basic.check_flatlines(station)
    # The mountain hut is too different in height to be a fair comparison.
    low = {k: s for k, s in stations.items() if k == sid or (s.elevation or 0) < 2400}
    out = []
    for day, times in by_day(low[sid].times()).items():
        sunny, night = [], []
        for t in times:
            mine, rest = low[sid].get(t, "temp_c"), others_median(low, sid, t, "temp_c")
            if mine is None or rest is None:
                continue
            light = low[sid].get(t, "ghi_wm2")
            if light > 400:
                sunny.append(mine - rest)
            elif light == 0:
                night.append(mine - rest)
        out.append((day, median(sunny) if len(sunny) >= 12 else None,
                    median(night) if night else None))
    return out


def draw(rows):
    width, height, left, top, bottom = 700, 168, 34, 18, 20
    low, high = -3.0, 6.0
    slot = (width - left - 6) / len(rows)
    y = lambda v: top + (high - v) / (high - low) * (height - top - bottom)
    x = lambda i: left + i * slot
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Daily temperature '
             'difference at S04 against other stations, sunny hours and night" '
             'font-family="Segoe UI, Helvetica, Arial" font-size="10" fill="#5d625e">']
    for value in (-2, 0, 2, 4, 6):
        parts.append(f'<line x1="{left}" x2="{width - 6}" y1="{y(value):.1f}" y2="{y(value):.1f}" '
                     f'stroke="{"#1f2320" if value == 0 else "#dfe1dc"}" stroke-width="0.8"/>'
                     f'<text x="{left - 5}" y="{y(value) + 3:.1f}" text-anchor="end">'
                     f'{value:+d}&#176;</text>' if value else
                     f'<line x1="{left}" x2="{width - 6}" y1="{y(0):.1f}" y2="{y(0):.1f}" '
                     f'stroke="#1f2320" stroke-width="0.8"/>'
                     f'<text x="{left - 5}" y="{y(0) + 3:.1f}" text-anchor="end">0</text>')
    for i, (day, sunny, night) in enumerate(rows):
        if sunny is not None:
            colour = "#9b2226" if day >= LEFT_OUT else "#d9a441" if day > REPAINT else "#9aa09b"
            parts.append(f'<rect x="{x(i) + 2:.1f}" y="{min(y(sunny), y(0)):.1f}" '
                         f'width="{slot - 4:.1f}" height="{abs(y(sunny) - y(0)):.1f}" fill="{colour}"/>')
        if night is not None:
            parts.append(f'<circle cx="{x(i) + slot / 2:.1f}" cy="{y(max(low, min(high, night))):.1f}" '
                         'r="2" fill="#fff" stroke="#1f2320" stroke-width="1"/>')
        if day.day in (1, 8, 15, 22, 29):
            parts.append(f'<text x="{x(i) + slot / 2:.1f}" y="{height - 6}" text-anchor="middle">'
                         f'{day.day} {day:%b}</text>')
    days = [r[0] for r in rows]
    for day, label in ((REPAINT, "post and fence painted"), (LEFT_OUT, "daytime left out from here")):
        if day in days:
            at = x(days.index(day))
            parts.append(f'<line x1="{at:.1f}" x2="{at:.1f}" y1="6" y2="{height - bottom}" '
                         'stroke="#1f2320" stroke-dasharray="3 3"/>'
                         f'<text x="{at + 4:.1f}" y="13" fill="#1f2320">{label}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    svg = draw(daily_differences(argv[1], argv[2] if len(argv) > 2 else "S04"))
    path = os.path.join(ROOT, "report.html")
    with open(path, encoding="utf-8") as handle:
        page = handle.read()
    page = re.sub(r"(<!-- chart:start -->).*?(<!-- chart:end -->)",
                  lambda m: f"{m.group(1)}\n{svg}\n    {m.group(2)}", page, flags=re.S)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(page)
    print("chart written into report.html")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
