# Decisions

## 1. The visit

**Foothills Community Garden (S04).** Its thermometer reads warm only in sunshine: about 3.7 °C above its usual gap in the last five sunny days. On 11 April at 16:00 UTC it read 22.2 °C while the middle of the other seven was 14.4 °C. Nights show no such rise.

Go on a clear morning, 9–11 am local. **First, before touching anything:** photograph the setup and compare with a second shaded thermometer for 15 minutes. If the shield is moved first, we lose the proof. Then look for paint on the shield or in its slots, clean or replace it, move it away from the white post and fence, compare again, and test the rain gauge if time remains.

**Why not Valley Library (S03), the second best?** It froze for 80 hours and sent four values of −40 or 85, the last on 8 April, so something is probably loose. But those values are easy to remove, the freeze ended on 21 March, and an intermittent fault may not show in one hour. The S04 error is growing and cannot be corrected later, because it depends on sun and wind.

## 2. My least certain call

`S04, temp_c, exclude, from 28 March`. By April I am fairly sure something is wrong. I am not sure when it began, or that paint is the cause.

- **For:** the gap grows with sunshine, nights do not rise, no other station triggers the same test, and the notebook records painting on 15 March.
- **Against:** paint should cause a jump on 15 March, but the gap grows over four weeks. From 16–27 March it is only −0.5 to +1.6 °C, and 9 March, before the painting, already reached +2.8 °C. In the last week S04's sunny-hour humidity was also not lower than the others, although air really warmed by 3 °C should read drier. So maybe only the temperature probe is heating, or part of this is a real warm spot.

I start at 28 March because the five-day middle value stays clearly raised from then. **One thing would settle it:** a reference thermometer beside the shield on a sunny morning. If they agree, the warmth is real and I withdraw the flag.

## 3. Where the AI was wrong

**Pressure steps.** The first AI-written detector put four flags on the mountain station, for example *"pressure step of +6.6 hPa … changed suddenly at 02 Mar 15:10 and stayed changed"* on a row about 11 April. One station had steps both up and down, the date did not match the row, and the notebook shows no work on that sensor. At 2913 m its pressure drifts against the others over hours. A swapped board changes between **two readings**, so the check now requires that. The false rows went; North Mesa's real step stayed.

**Rain threshold.** It set `RAIN_MISSED_MM = 8.0` and called South Hills' gauge blocked on 6–7 March. Missing 8 mm over two patchy days is ordinary, and that station had a warm windy spell then. The real blockage at S04 missed about 31 mm and released 33.4 mm when cleaned. I raised the limit to 15 mm, which is still a judgement from very few examples.

## 4. Next year: 500 stations, unattended

- **Change:** compare each station with about eight neighbours chosen by distance and height. Comparing all pairs grows with the square of the network (about two days of computing at 500). Run daily, remember earlier flags, learn each station's normal gaps by season, and send one ranked line per station with the amount of data affected. A person checks a random sample weekly so we know the false-alarm rate.
- **Drop:** the "keep" rows, quoting the notebook, and the assumption of one change per record.
- **Automate:** removing impossible values and identical repeats, always reversibly.
- **Refuse to automate:** applying clock, pressure or wind corrections to the archive, editing station positions, deleting raw data, or sending a person out. If many stations fail on one day, the checker should suspect weather or itself and stop.

## 5. Solar noon at S04, 20 March 2025, by hand

- Longitude is 105.146° W and the Earth turns 15° per hour: 105.146 ÷ 15 = 7.01 h, so average noon is **19:00.6 UTC**.
- Around 20 March the sundial is about 7.5 minutes behind the clock (equation of time).
- 19:00.6 + 7.5 min ≈ **19:08 UTC** (13:08 local daylight time).

**Use here:** on a clear day sunlight should rise and fall evenly around this time, which tests a logger clock without GPS. The stations are within about one degree of longitude, so one peaking hours away (South Hills' raw stamps after 24 March are 6 h early) has a clock problem, not different weather.
