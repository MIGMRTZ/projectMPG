"""Cross-module regression tests without connected hardware."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from log_drive import write_checkpoint
from sim_drive import simulated_drive

ROOT = Path(__file__).resolve().parent
MODULES = (
    "analyze", "climb_analysis", "coach_test", "compare_drives",
    "first_log", "gps_nmea", "gps_test", "log_drive",
    "plot_elevation", "sensor_collection", "sim_drive",
)

# Import each module in a fresh process with common side effects blocked.
IMPORT_GUARD = """
import builtins, importlib, io, os, socket, subprocess, sys, threading
def forbidden(*args, **kwargs):
    raise RuntimeError("side effect during import")
original_open, original_io_open = builtins.open, io.open
def guarded_open(file, mode="r", *args, **kwargs):
    if any(flag in mode for flag in "wax+"):
        forbidden()
    return original_open(file, mode, *args, **kwargs)
def guarded_io_open(file, mode="r", *args, **kwargs):
    if any(flag in mode for flag in "wax+"):
        forbidden()
    return original_io_open(file, mode, *args, **kwargs)
builtins.open, io.open = guarded_open, guarded_io_open
os.system = subprocess.Popen = socket.socket = threading.Thread.start = forbidden
importlib.import_module(sys.argv[1])
"""

class RegressionTests(unittest.TestCase):
    def test_imports_are_quiet_and_do_not_start_work(self):
        with tempfile.TemporaryDirectory() as directory:
            sentinel = Path(directory) / "drive_log.json"
            sentinel.write_text("preserve me", encoding="utf-8")
            env = {**os.environ, "PYTHONPATH": str(ROOT)}
            for module in MODULES:
                with self.subTest(module=module):
                    result = subprocess.run(
                        [sys.executable, "-B", "-c", IMPORT_GUARD, module],
                        cwd=directory, env=env, capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(result.stderr, "")
                    self.assertEqual(sentinel.read_text(encoding="utf-8"), "preserve me")
                    self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), ["drive_log.json"])

    def test_interrupted_replace_preserves_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "drive.json"
            rows = simulated_drive()
            write_checkpoint(path, rows[:31])
            before = path.read_bytes()
            # An interruption before the atomic replace must not damage the old file.
            with patch("log_drive.os.replace", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    write_checkpoint(path, rows)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), rows[:31])
            self.assertEqual([p.name for p in Path(directory).iterdir()], ["drive.json"])

    @unittest.skipUnless(importlib.util.find_spec("matplotlib"), "matplotlib not installed")
    def test_checkpointed_simulation_reaches_all_offline_tools(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            recording, image = base / "recording.json", base / "elevation.png"
            rows = simulated_drive()
            # Exercise the logger's atomic storage with deterministic simulated data.
            write_checkpoint(recording, rows)
            self.assertEqual(json.loads(recording.read_text(encoding="utf-8")), rows)
            env = {**os.environ, "MPLBACKEND": "Agg", "MPLCONFIGDIR": str(base / "mpl")}
            def run_script(script, *args):
                result = subprocess.run(
                    [sys.executable, str(ROOT / script), *map(str, args)],
                    cwd=directory, env=env, capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout
            summary = run_script("analyze.py", recording)
            self.assertIn("25 mpg", summary)
            run_script("plot_elevation.py", recording, "--output", image)
            self.assertTrue(image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
            replay = run_script("coach_test.py", recording)
            for advice in ("hold speed - climb ahead", "coast - dip ahead", "no current advice"):
                self.assertIn(advice, replay)

    def test_tutorial_still_runs_when_called_as_a_script(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, str(ROOT / "first_log.py")],
                cwd=directory, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("slowdowns detected:", result.stdout)
            rows = json.loads((Path(directory) / "drive_log.json").read_text(encoding="utf-8"))
            self.assertEqual(len(rows), 3)

if __name__ == "__main__":
    unittest.main()
