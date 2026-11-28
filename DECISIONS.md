# Decisions

## 1. The visit

Send the technician to S04 (Foothills Community Garden) on a clear morning around 9–11 am local time, when the heating error shows most. First, compare the temperature reading against a shaded handheld thermometer before touching anything so the evidence is not disturbed, then check the shield for white paint from March 15, blocked air vents, or direct sun. After that, check the rain gauge funnel to make sure no new leaves fell in since April 2.

I picked S04 over S03 (Valley Library) because S04 has a current heating problem that keeps spoiling daytime temperature readings until fixed. Over the last five sunny days, S04 ran about +3.7 °C above its usual gap to the network while nights stayed normal, and you cannot fix sunlight heating with a simple number because clouds and wind change it. On S03, only the March 18–21 freeze ended on its own—bad spikes (-40 °C and 85 °C) continued up to April 8—but those single bad points are easy to filter out in code.

## 2. My least certain call

I am least sure about the start date of the S04 daytime warm bias (temp_c, exclude, starting 2025-03-28).

- Why March 28 makes sense: From March 28 to April 5, S04's daytime gap over nearby stations moved up and down around +0.6 to +2.1 °C, and then climbed clearly after April 5—passing +5 °C on April 11 (about +3.7 °C above S04's usual gap over the last five sunny days)—while night readings stayed normal.
- Why the date is uncertain: The notes say the fence and post were painted white on March 15, almost two weeks earlier. From March 16 to March 27, the daily daytime gap was small (-0.5 °C to +1.6 °C), and March 9—before any painting—already reached +2.8 °C for an unknown reason.

Running a calibrated shaded thermometer next to S04 for one sunny day before and after cleaning or shading the shield would settle this.

## 3. Where the AI was wrong

An AI tool wrote the rules for the first run of the checker, which gave false alarms on S01 pressure and S06 rain:

`S01,pressure_hpa,2025-03-08 14:40,2025-03-17 10:40,pressure step of +1.7 hPa,correct`

`S06,rain_mm,2025-03-06 06:50,2025-03-07 23:50,rain gauge blocked,exclude,recorded nothing from 06 Mar 06:50 while the other stations collected a median 8 mm`

The AI session pointed these false alarms out first, and then I checked stations.csv and the data files myself. S01 is at 2,913 m, so normal weather fronts caused bigger pressure swings than at lower stations (+1.7, -2.0, +2.6, and +6.6 hPa) instead of a sensor fault. S06 recorded 0 mm while other stations collected a median 8 mm spread over 6–7 March with no later flush, which suggests a false alarm rather than a clogged funnel (unlike S04, which stayed at 0 mm while 31 mm fell over 29 March to 2 April and dumped 33.4 mm on April 2 when cleaned).

## 4. Next year, 500 stations

At 500 stations, comparing every station with all 499 others will be too slow and will mix different elevations and local weather.

- Change: Compare each station only with its 5 to 8 nearest neighbors (within 50 km and ±300 m elevation), and store baseline offsets measured during a known healthy check (like at installation) so a fault present from day one is easier to spot.
- Drop: Drop the "keep" rows for normal cold fronts and wind spells, because nobody will read thousands of "keep" flags in an unattended 500-station run.
- Never automate: Never automatically overwrite raw data files or apply big temperature fixes without human review, and never send a technician without someone checking the chart first.

## 5. By hand

From stations.csv, station S04 is at longitude 105.146° W.

- Earth turns 15° per hour, so 105.146° / 15 = 7.01 hours (about 7 hours 1 minute behind UTC).
- On 20 March 2025, the equation of time puts real solar noon about 7.5 minutes after clock noon.
- Adding both to 12:00 gives roughly 19:08 UTC (12:00 + 7h 01m + 7.5m).

GPS found S06's 6-hour clock error, and checking when sunlight (ghi_wm2) peaks on clear days could confirm a clock shift even if GPS logs were missing.
