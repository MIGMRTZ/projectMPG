import math
import unittest
from unittest.mock import patch
import analyze
import compare_drives
import log_drive

def reading(t, speed=60, fuel=2):
    return {"timestamp": t, "speed_mph": speed, "fuel_rate_gph": fuel}

class AnalysisTests(unittest.TestCase):
    def test_known_matched_intervals_and_weighted_speed(self):
        drive = [reading(0, 60, 2), reading(10, 30, 1), reading(20, 0, 0)]
        result = analyze.summarize(drive)
        self.assertAlmostEqual(result["miles"], .25)
        self.assertAlmostEqual(result["gallons"], 30 / 3600)
        self.assertAlmostEqual(result["mpg"], 30)
        self.assertAlmostEqual(result["avg_speed"], 45)
        self.assertEqual(result["matched_intervals"], 2)
        self.assertIn("speed integration", result["distance_method"])
        self.assertIn("mph", analyze.format_summary(result))
        self.assertIn("mpg", analyze.format_summary(result))

    def test_empty_one_and_empty_segment_are_unavailable(self):
        for drive in ([], [reading(0)], compare_drives.segment([], 0, 10)):
            result = analyze.summarize(drive)
            self.assertIsNone(result["mpg"])
            self.assertIsNone(result["miles"])
            self.assertIn("unavailable", result["status"])
        self.assertIsNone(analyze.top_speed([]))

    def test_zero_mpg_differs_from_zero_fuel(self):
        stopped = analyze.summarize([reading(0, 0, 1), reading(1, 0, 1)])
        no_fuel = analyze.summarize([reading(0, 60, 0), reading(1, 60, 0)])
        self.assertEqual(stopped["mpg"], 0)
        self.assertIsNone(no_fuel["mpg"])
        self.assertIn("fuel is zero", no_fuel["status"])

    def test_invalid_time_and_measurements_are_excluded_without_bridging(self):
        drive = [reading(0), reading(0), reading(-1), reading(20)]
        result = analyze.summarize(drive)
        self.assertEqual(result["exclusion_reasons"]["time"], 3)
        self.assertIsNone(result["mpg"])
        drive = [reading(0, float("nan"), 1), reading(1, 60, -1), reading(2, 60, 1)]
        result = analyze.summarize(drive)
        self.assertEqual(result["exclusion_reasons"], {"time": 0, "speed": 1, "fuel": 1})
        self.assertIsNone(result["mpg"])
        self.assertIsNone(analyze.number(float("inf")))

    def test_partial_coverage_uses_matching_intervals(self):
        drive = [reading(0, 60, 2), reading(10, 30, None), reading(20, 0, 0)]
        result = analyze.summarize(drive)
        self.assertAlmostEqual(result["miles"], 60 * 10 / 3600)
        self.assertAlmostEqual(result["gallons"], 2 * 10 / 3600)
        self.assertAlmostEqual(result["mpg"], 30)
        self.assertEqual(result["matched_intervals"], 1)
        self.assertEqual(result["exclusion_reasons"]["fuel"], 1)
        self.assertAlmostEqual(result["avg_speed"], 45)
        self.assertIsNone(analyze.number(10 ** 1000))

    def test_segment_keeps_invalid_reading_as_barrier(self):
        selected = compare_drives.segment([reading(0), {}, reading(2)], 0, 10)
        self.assertEqual(len(selected), 3)
        self.assertEqual(analyze.summarize(selected)["matched_intervals"], 0)

    def test_decreases_are_sample_pairs_not_events(self):
        drive = [reading(0, 60), reading(1, 50), reading(2, 40)]
        self.assertEqual(analyze.count_decreasing_samples(drive), 2)
        self.assertEqual(analyze.count_slowdowns(drive), 2)

    def test_model_metadata_and_raw_maf_are_saved(self):
        maf = 14.7 * 453.6 * 6.17 / 3600
        self.assertAlmostEqual(log_drive.fuel_rate_gph(maf), 1)
        class GPS:
            def snapshot(self):
                return {}
        with patch.object(log_drive, "read_obd", return_value=({"speed_mph": 60, "maf_g_s": maf}, [])):
            item, issues = log_drive.get_reading(None, GPS(), None)
        self.assertEqual(issues, [])
        self.assertEqual(item["maf_g_s"], maf)
        self.assertEqual(item["fuel_model"]["air_fuel_ratio"], 14.7)
        self.assertAlmostEqual(item["fuel_rate_gph"], 1)

if __name__ == "__main__":
    unittest.main()
