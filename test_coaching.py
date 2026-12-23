import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import coach_test as coach

def reading(t, altitude=0, speed=50):
    return {"timestamp": t, "altitude_m": altitude, "speed_mph": speed}

class CoachingTests(unittest.TestCase):
    def test_window_is_bounded_and_uses_latest_valid_fix(self):
        drive = [reading(0, 100), reading(6, 101), reading(12, 110),
                 reading(15, 105), reading(16, 300)]
        self.assertEqual(coach.elevation_trend(drive, 0), 5)
        beyond = [reading(0, 100), reading(5), reading(10), reading(16, 200)]
        self.assertIsNone(coach.elevation_trend(beyond, 0))
        far = [reading(0, 100), reading(5), reading(10), reading(300, 200)]
        self.assertIsNone(coach.elevation_trend(far, 0))
        early = [reading(0), reading(5, 20), reading(10, 30)]
        self.assertIsNone(coach.elevation_trend(early, 0))

    def test_missing_terrain_and_bad_times_are_unavailable(self):
        self.assertIsNone(coach.elevation_trend([reading(0, None), reading(5), reading(15)], 0))
        self.assertIsNone(coach.elevation_trend([reading(0), reading(5), reading(15, None)], 0))
        self.assertIsNone(coach.elevation_trend([reading(0), reading(5), reading(5), reading(15, 6)], 0))
        self.assertIsNone(coach.elevation_trend([reading(0), reading(11), reading(15, 6)], 0))
        self.assertIsNone(coach.elevation_trend([], 0))

    def test_start_hold_clear_and_reverse_in_both_directions(self):
        self.assertEqual(coach.choose_advice(25, 5, None)[0], coach.CLIMB)
        self.assertEqual(coach.choose_advice(50, 3, coach.CLIMB)[0], coach.CLIMB)
        self.assertIsNone(coach.choose_advice(50, 2.9, coach.CLIMB)[0])
        self.assertEqual(coach.choose_advice(50, -5, coach.CLIMB)[0], coach.COAST)
        self.assertEqual(coach.choose_advice(50, -3, coach.COAST)[0], coach.COAST)
        self.assertIsNone(coach.choose_advice(50, -2.9, coach.COAST)[0])
        self.assertEqual(coach.choose_advice(50, 5, coach.COAST)[0], coach.CLIMB)
        self.assertEqual(coach.choose_advice(50, -5, None)[0], coach.COAST)

    def test_missing_inputs_and_low_speed_clear(self):
        for speed, trend in ((None, 8), (24, 8), (50, None), (float("nan"), 8)):
            self.assertIsNone(coach.choose_advice(speed, trend, coach.CLIMB)[0])

    def test_replay_evaluates_every_reading_and_emits_clear(self):
        drive = [reading(i) for i in range(7)]
        trends = [6, 4, -6, -4, 0, 6, None]
        with patch.object(coach, "elevation_trend", side_effect=lambda d, i, h: trends[i]):
            events = list(coach.replay_transitions(drive))
        self.assertEqual([e["index"] for e in events], [0, 2, 4, 5, 6])
        self.assertEqual([e["state"] for e in events],
                         [coach.CLIMB, coach.COAST, None, coach.CLIMB, None])
        self.assertIn("terrain unavailable", events[-1]["reason"])

    def test_discontinuous_time_clears_then_can_restart(self):
        drive = [reading(0), reading(0), reading(1)]
        with patch.object(coach, "elevation_trend", return_value=6):
            events = list(coach.replay_transitions(drive))
        self.assertEqual([e["state"] for e in events], [coach.CLIMB, None, coach.CLIMB])
        self.assertIn("timestamp", events[1]["reason"])

    def test_cli_reports_offline_and_clear(self):
        drive = [reading(t, t * .4) for t in (0, 5, 10, 15, 20)]
        with tempfile.TemporaryDirectory() as temp:
            path = os.path.join(temp, "drive.json")
            with open(path, "w") as f:
                json.dump(drive, f)
            result = subprocess.run([sys.executable, coach.__file__, path], capture_output=True, text=True, check=True)
        self.assertIn("Offline replay", result.stdout)
        self.assertIn(coach.CLIMB, result.stdout)
        self.assertIn("reading 2 (10.0s): no current advice", result.stdout)
        self.assertIn("terrain unavailable", result.stdout)

if __name__ == "__main__":
    unittest.main()
