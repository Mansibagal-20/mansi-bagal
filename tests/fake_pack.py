"""Build a small made-up data pack with known faults, so the checker can be tested
on something it was not tuned on. Different station names, dates, place and season."""
import math
import os
import random
from datetime import datetime, timedelta

START = datetime(2024, 9, 1)
DAYS = 24
STEP = timedelta(minutes=10)
STATIONS = {"A1": (18.50, 73.85, 560), "A2": (18.62, 73.80, 590), "A3": (18.46, 73.93, 570),
            "A4": (18.57, 73.74, 610), "A5": (18.41, 73.81, 640), "A6": (18.55, 73.96, 555)}
HEADER = "timestamp_utc,temp_c,rh_pct,pressure_hpa,wind_kmh,wind_dir_deg,rain_mm,ghi_wm2"


def weather(seed=7):
    """One shared sky for all stations."""
    rng = random.Random(seed)
    sky, t, pressure, wind = [], START, 0.0, 9.0
    cloud = 0.8
    while t < START + timedelta(days=DAYS):
        if t.hour == 0 and t.minute == 0:
            cloud = rng.uniform(0.55, 1.0)
        pressure = 0.995 * pressure + rng.gauss(0, 0.12)
        wind = max(1.0, 0.97 * wind + 0.3 + rng.gauss(0, 0.6))
        local = t.hour + t.minute / 60 + 73.85 / 15
        sun = max(0.0, math.sin(math.pi * (local - 6) / 12)) if 6 <= local % 24 <= 18 else 0.0
        temp = 24 + 6 * math.sin(2 * math.pi * (local - 9) / 24) + rng.gauss(0, 0.15)
        rain = t.day % 5 == 0 and 8 <= t.hour < 14
        sky.append((t, temp, pressure, wind, sun * cloud * 950, rain))
        t += STEP
    return sky


def nmea(body):
    total = 0
    for char in body:
        total ^= ord(char)
    return f"${body}*{total:02X}"


def ddmm(value, width):
    whole = int(value)
    return f"{whole:0{width}d}{(value - whole) * 60:07.4f}"


def build(folder, faults=(), seed=7):
    faults = set(faults)
    rng = random.Random(seed + 1)
    os.makedirs(os.path.join(folder, "data"), exist_ok=True)
    os.makedirs(os.path.join(folder, "gps"), exist_ok=True)
    day = lambda n: START + timedelta(days=n)

    with open(os.path.join(folder, "stations.csv"), "w", encoding="utf-8") as sheet:
        sheet.write("station_id,name,lat,lon,elevation_m,installed,logger_interval_min\n")
        for sid, (lat, lon, height) in STATIONS.items():
            shown = lat + 0.3 if sid == "A6" and "position" in faults else lat
            sheet.write(f"{sid},Test {sid},{shown},{lon},{height},2023-01-01,10\n")

    sky = weather(seed)
    for index, (sid, (lat, lon, height)) in enumerate(STATIONS.items()):
        lines, gps = [], []
        for t, temp, pressure, wind, light, rain in sky:
            behind = timedelta(hours=5) if ("clock" in faults and sid == "A1" and t >= day(14)) \
                else timedelta(0)
            logger = t - behind
            values = {
                "temp": temp - (height - 560) * 0.0065 + rng.gauss(0, 0.25),
                "rh": min(100, max(5, 95 - (temp - 18) * 5 + rng.gauss(0, 1.5))),
                "p": 1010 * math.exp(-height / 8600) + pressure + rng.gauss(0, 0.08),
                "wind": max(0, wind * (1 + 0.04 * index) + rng.gauss(0, 0.5)),
                "dir": (220 + rng.randint(-25, 25)) % 360,
                "rain": 0.4 if rain else 0.0,
                "ghi": max(0, light + (rng.gauss(0, 8) if light > 0 else 0)),
            }
            if "pressure" in faults and sid == "A2" and t >= day(11) + timedelta(hours=5):
                values["p"] += 5.5
            if "wind" in faults and sid == "A3" and t >= day(13):
                values["wind"] /= 3.6
            if "sun_bias" in faults and sid == "A4" and t >= day(13):
                values["temp"] += 5.0 * values["ghi"] / 900
            if "frozen" in faults and sid == "A5" and day(6) <= t < day(8):
                values["temp"] = 21.3
            if "rain" in faults and sid == "A5" and day(8) <= t < day(21):
                values["rain"] = 0.0
            if "spike" in faults and sid == "A6" and t == day(4) + timedelta(hours=3):
                values["temp"] = 85.0
            if "gap" in faults and sid == "A2" and day(3) <= t < day(4):
                continue
            line = (f"{logger:%Y-%m-%d %H:%M},{values['temp']:.1f},{values['rh']:.0f},"
                    f"{values['p']:.1f},{values['wind']:.1f},{values['dir']},"
                    f"{values['rain']:.1f},{values['ghi']:.0f}")
            lines.append(line)
            if t.minute == 0:
                body = (f"GPRMC,{t:%H%M%S}.00,A,{ddmm(lat, 2)},N,{ddmm(lon, 3)},E,0.0,0.0,"
                        f"{t:%d%m%y},,,A")
                gps.append(f"{logger:%Y-%m-%d %H:%M:%S},{nmea(body)}")
        if "duplicate" in faults and sid == "A4":
            lines += [x for x in lines if x.startswith(f"{day(5):%Y-%m-%d}")]
        if "garbage" in faults:
            lines.insert(50, "not,a,real,row")
            lines.insert(60, f"{day(0):%Y-%m-%d} 10:35,,abc,,,,,")
            gps.insert(3, "rubbish line without a sentence")
        with open(os.path.join(folder, "data", sid + ".csv"), "w", encoding="utf-8") as out:
            out.write(HEADER + "\n" + "\n".join(lines) + "\n")
        if not ("no_gps" in faults and sid == "A1"):
            with open(os.path.join(folder, "gps", sid + ".nmea"), "w", encoding="ascii") as out:
                out.write("\n".join(gps) + "\n")
    return folder
