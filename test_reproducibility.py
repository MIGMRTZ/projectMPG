"""Hardware-free checks for the simulator, CLI paths, and safe output handling."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from plot_elevation import series
from sim_drive import simulated_drive

ROOT = Path(__file__).resolve().parent

class ReproducibilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)

    def run_script(self, name, *args):
        return subprocess.run([sys.executable, str(ROOT / name), *map(str, args)],
                              cwd=self.directory, text=True, capture_output=True)

    def test_simulator_is_deterministic_and_refuses_overwrite(self):
        a, b = self.directory / "a.json", self.directory / "b.json"
        self.assertEqual(self.run_script("sim_drive.py", "--output", a).returncode, 0)
        self.assertEqual(self.run_script("sim_drive.py", "--output", b).returncode, 0)
        self.assertEqual(a.read_bytes(), b.read_bytes())
        rows = json.loads(a.read_text())
        self.assertEqual(len(rows), 61)
        self.assertEqual(rows[0]["timestamp"] + 60, rows[-1]["timestamp"])
        self.assertTrue(all({"lat", "lon", "altitude_m", "speed_mph", "fuel_rate_gph"} <= row.keys() for row in rows))
        before = a.read_bytes()
        self.assertNotEqual(self.run_script("sim_drive.py", "--output", a).returncode, 0)
        self.assertEqual(a.read_bytes(), before)

    def test_recording_and_segment_paths_feed_offline_tools(self):
        path = self.directory / "recording with spaces.json"
        self.assertEqual(self.run_script("sim_drive.py", "--output", path).returncode, 0)
        analysis = self.run_script("analyze.py", path)
        self.assertEqual(analysis.returncode, 0, analysis.stderr)
        self.assertIn("25 mpg", analysis.stdout)
        comparison = self.run_script("compare_drives.py", "--start", 0, "--end", 30, path)
        self.assertEqual(comparison.returncode, 0, comparison.stderr)
        self.assertIn("segment 0-30s", comparison.stdout)
        climb = self.run_script("climb_analysis.py", path, "--start", 0, "--end", 30)
        self.assertEqual(climb.returncode, 0, climb.stderr)
        self.assertIn("31 readings", climb.stdout)
        replay = self.run_script("coach_test.py", path)
        self.assertEqual(replay.returncode, 0, replay.stderr)
        for phrase in ("hold speed - climb ahead", "coast - dip ahead", "no current advice"):
            self.assertIn(phrase, replay.stdout)
        self.assertNotEqual(self.run_script("compare_drives.py", "--start", 30, "--end", 0, path).returncode, 0)

    def test_plot_series_omits_missing_values(self):
        rows = simulated_drive()
        rows[1].pop("altitude_m")
        alt_t, alt, speed_t, speed = series(rows)
        self.assertEqual((len(alt), len(speed)), (60, 61))
        self.assertNotIn(1, alt_t)
        self.assertIn(1, speed_t)
        self.assertEqual(series([{}, {"timestamp": None}]), ([], [], [], []))

    @unittest.skipUnless(importlib.util.find_spec("matplotlib"), "matplotlib not installed")
    def test_plot_cli_creates_png_and_refuses_overwrite(self):
        path, image = self.directory / "recording.json", self.directory / "plot.png"
        self.assertEqual(self.run_script("sim_drive.py", "--output", path).returncode, 0)
        plotted = self.run_script("plot_elevation.py", path, "--output", image)
        self.assertEqual(plotted.returncode, 0, plotted.stderr)
        self.assertTrue(image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        before = image.read_bytes()
        self.assertNotEqual(self.run_script("plot_elevation.py", path, "--output", image).returncode, 0)
        self.assertEqual(image.read_bytes(), before)

    def test_logger_refuses_existing_output_before_hardware_start(self):
        path = self.directory / "existing.json"
        path.write_text("keep")
        result = self.run_script("log_drive.py", "--output", path)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(path.read_text(), "keep")

    def test_launcher_rejects_bad_address(self):
        result = subprocess.run(["bash", str(ROOT / "drive.sh"), "--adapter", "bad"],
                                text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("valid --adapter", result.stderr)

if __name__ == "__main__":
    unittest.main()
