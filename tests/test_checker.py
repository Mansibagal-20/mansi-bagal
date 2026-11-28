"""Run with:  python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import checker                      # noqa: E402
from fake_pack import START, build  # noqa: E402

ALL_FAULTS = ["clock", "pressure", "wind", "sun_bias", "frozen", "rain",
              "spike", "gap", "duplicate", "position"]


def run_on(faults):
    with tempfile.TemporaryDirectory() as folder:
        flags, _ = checker.run(build(folder, faults))
    return flags


class CleanPack(unittest.TestCase):
    def test_no_false_alarms(self):
        problems = [f.row() for f in run_on([]) if f.action != "keep"]
        self.assertEqual(problems, [])


class InjectedFaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flags = run_on(ALL_FAULTS)

    def find(self, sid, code):
        found = [f for f in self.flags if f.station_id == sid and f.code == code]
        self.assertTrue(found, f"{code} at {sid} was not detected")
        return found[0]

    def assertNear(self, when, day, hours=3):
        self.assertLessEqual(abs(when - (START + timedelta(days=day))), timedelta(hours=hours))

    def test_clock_offset_and_start(self):
        flag = self.find("A1", "clock")
        self.assertEqual(flag.value, -5 * 3600)
        self.assertNear(flag.start, 14, hours=1)

    def test_pressure_step(self):
        flag = self.find("A2", "pressure_step")
        self.assertAlmostEqual(flag.value, 5.5, delta=0.5)
        self.assertNear(flag.start, 11 + 5 / 24, hours=1)

    def test_wind_unit_change(self):
        flag = self.find("A3", "wind_scale")
        self.assertEqual(flag.action, "correct")
        self.assertIn("3.6", flag.note)
        self.assertNear(flag.start, 13, hours=12)

    def test_sunshine_bias(self):
        flag = self.find("A4", "sun_bias")
        self.assertNear(flag.start, 13, hours=72)

    def test_frozen_sensor(self):
        flag = self.find("A5", "flat")
        self.assertNear(flag.start, 6, hours=1)
        self.assertNear(flag.end, 8, hours=1)

    def test_blocked_rain_gauge(self):
        self.find("A5", "rain_blocked")

    def test_impossible_value(self):
        self.find("A6", "limit")

    def test_gap_and_duplicates(self):
        self.assertEqual(self.find("A2", "gap").value, 144)
        self.assertEqual(self.find("A4", "duplicate").value, 144)

    def test_wrong_sheet_position(self):
        self.assertAlmostEqual(self.find("A6", "position").value, 33, delta=2)

    def test_nothing_blamed_on_the_wrong_station(self):
        expected = {("A1", "clock"), ("A2", "pressure_step"), ("A2", "gap"), ("A3", "wind_scale"),
                    ("A4", "sun_bias"), ("A4", "duplicate"), ("A5", "flat"),
                    ("A5", "rain_blocked"), ("A6", "limit"), ("A6", "position")}
        found = {(f.station_id, f.code) for f in self.flags if f.action != "keep"}
        self.assertEqual(found - expected, set())


class Rough(unittest.TestCase):
    def test_bad_lines_do_not_crash(self):
        run_on(["garbage"])

    def test_clock_found_from_sunlight_without_gps(self):
        flags = run_on(["clock", "no_gps"])
        found = [f for f in flags if f.station_id == "A1" and f.code == "clock_sun"]
        self.assertTrue(found)
        self.assertAlmostEqual(found[0].value, 300, delta=20)

    def test_pack_with_only_data_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            build(folder)
            os.remove(os.path.join(folder, "stations.csv"))
            for name in os.listdir(os.path.join(folder, "gps")):
                os.remove(os.path.join(folder, "gps", name))
            checker.run(folder)


if __name__ == "__main__":
    unittest.main()
