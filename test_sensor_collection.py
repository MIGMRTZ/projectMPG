"""Hardware-free regression tests for resilient sensor collection."""
import json
import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import gps_nmea
import log_drive
from sensor_collection import GPSReader, read_obd

def sentence(body):
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    return f"${body}*{checksum:02X}"

RMC = "GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,,,A"
GGA = "GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,"

class GPSTests(unittest.TestCase):
    def test_matching_fix_freshness_and_time_mismatch(self):
        fix = gps_nmea.GPSFix(max_age=5, time_tolerance=1)
        self.assertTrue(fix.feed(sentence(RMC), 10, 100))
        self.assertTrue(fix.feed(sentence(GGA), 10.1, 100.1))
        snapshot = fix.snapshot(11)
        self.assertAlmostEqual(snapshot["lat"], 48 + 7.038 / 60)
        self.assertAlmostEqual(snapshot["lon"], 11 + 31 / 60)
        self.assertAlmostEqual(snapshot["gps_speed_mph"], 22.4 * 1.15078)
        self.assertEqual(snapshot["altitude_m"], 545.4)
        self.assertEqual(snapshot["gps_received_at"], 100)
        self.assertEqual(fix.snapshot(16), {})
        fix.feed(sentence(RMC), 20, 200)
        fix.feed(sentence(GGA.replace("123519", "123522")), 20, 200)
        self.assertNotIn("altitude_m", fix.snapshot(21))

    def test_invalid_sentences_clear_stale_fix(self):
        fix = gps_nmea.GPSFix()
        self.assertTrue(fix.feed(sentence(RMC), 10, 100))
        self.assertFalse(fix.feed(sentence(RMC)[:-2] + "00", 11, 101))
        self.assertEqual(fix.snapshot(11), {})
        for bad in (RMC.replace(",A,", ",V,"), RMC.replace("4807.038", "4860.000"),
                    RMC.replace("123519", "1235e1"), RMC.replace("4807.038", "48e7.038")):
            with self.assertRaises(ValueError):
                gps_nmea.parse_sentence(sentence(bad))
        with self.assertRaises(ValueError):
            gps_nmea.parse_sentence("$GPRMC,short*00")

class Quantity:
    def __init__(self, magnitude):
        self.magnitude = magnitude
    def to(self, unit):
        return self

class Response:
    def __init__(self, value):
        self.value = Quantity(value)
    def is_null(self):
        return False

class Connection:
    def __init__(self, values, connected=True):
        self.values, self.connected, self.closed = values, connected, False
    def query(self, command):
        value = self.values.get(command)
        if isinstance(value, Exception):
            raise value
        return None if value is None else Response(value)
    def is_connected(self):
        return self.connected
    def close(self):
        self.closed = True

COMMANDS = SimpleNamespace(SPEED="speed", MAF="maf", RPM="rpm", ENGINE_LOAD="load")

class OBDTests(unittest.TestCase):
    def test_optional_missing_required_missing_and_gps_failure(self):
        conn = Connection({"speed": 20, "maf": 4, "rpm": None, "load": OSError("offline")})
        fields, issues = read_obd(conn, COMMANDS)
        times = fields.pop("measurement_times")
        self.assertEqual(set(times), {"speed_mph", "maf_g_s"})
        self.assertEqual(fields, {"speed_mph": 20.0, "maf_g_s": 4.0})
        self.assertEqual(len(issues), 2)
        class BrokenGPS:
            def snapshot(self):
                raise OSError("GPS disconnected")
        row, issues = log_drive.get_reading(conn, BrokenGPS(), COMMANDS)
        self.assertEqual(row["speed_mph"], 20)
        self.assertNotIn("lat", row)
        self.assertGreaterEqual(row["timestamp"], row["sample_started_at"])
        self.assertTrue(any("GPS snapshot" in issue for issue in issues))
        conn.values["maf"] = None
        self.assertIsNone(read_obd(conn, COMMANDS)[0])
        conn.values["maf"] = float("nan")
        self.assertIsNone(read_obd(conn, COMMANDS)[0])

    def test_reconnect_is_bounded_and_closes_failed_handles(self):
        first, second = Connection({}, False), Connection({}, True)
        handles = iter([first, second])
        module = SimpleNamespace(OBD=lambda path: next(handles))
        with patch.object(log_drive.time, "sleep"):
            self.assertIs(log_drive.connect_obd(module, lambda: False), second)
        self.assertTrue(first.closed)
        self.assertFalse(second.closed)

    def test_atomic_checkpoint_preserves_previous_data_on_replace_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "drive.json")
            log_drive.write_checkpoint(path, [{"speed_mph": 1}])
            with patch.object(log_drive.os, "replace", side_effect=OSError("disk")):
                with self.assertRaises(OSError):
                    log_drive.write_checkpoint(path, [{"speed_mph": 2}])
            with open(path, encoding="utf-8") as stream:
                self.assertEqual(json.load(stream), [{"speed_mph": 1}])

class WorkerTests(unittest.TestCase):
    def test_temporary_disconnect_recovers_and_closes(self):
        class Port:
            def __init__(self):
                self.first, self.closed = True, False
            def readline(self):
                if self.first:
                    self.first = False
                    return (sentence(RMC) + "\r\n").encode("ascii")
                time.sleep(0.01)
                return b""
            def close(self):
                self.closed = True
        port = Port()
        calls = []
        def factory(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise OSError("disconnected")
            return port
        reader = GPSReader(factory)
        reader.stop_event.wait = lambda delay: False
        reader.start()
        try:
            deadline = time.monotonic() + 2
            while not reader.snapshot() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertIn("lat", reader.snapshot())
        finally:
            reader.stop()
        self.assertEqual(len(calls), 2)
        self.assertTrue(port.closed)

    def test_persistent_failure_stops_after_limit(self):
        calls = []
        def factory(*args, **kwargs):
            calls.append(1)
            raise OSError("offline")
        reader = GPSReader(factory, attempts=3)
        reader.stop_event.wait = lambda delay: False
        reader.start()
        reader.thread.join(2)
        self.assertFalse(reader.thread.is_alive())
        self.assertEqual(len(calls), 3)
        self.assertEqual(reader.snapshot(), {})
        reader.stop()

class MainTests(unittest.TestCase):
    def test_interrupt_saves_and_closes(self):
        conn = Connection({"speed": 25, "maf": 5})
        class FakeGPS:
            started = stopped = False
            def start(self):
                self.started = True
            def stop(self):
                self.stopped = True
            def snapshot(self):
                return {}
        gps = FakeGPS()
        obd = SimpleNamespace(OBD=lambda path: conn, commands=COMMANDS)
        serial = SimpleNamespace(Serial=object())
        original = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                with patch.dict("sys.modules", {"obd": obd, "serial": serial}), patch.object(log_drive, "GPSReader", return_value=gps), patch.object(log_drive.time, "sleep", side_effect=KeyboardInterrupt):
                    log_drive.main()
                files = os.listdir(directory)
                self.assertEqual(len(files), 1)
                with open(files[0], encoding="utf-8") as stream:
                    rows = json.load(stream)
                self.assertEqual(rows[0]["speed_mph"], 25)
                self.assertNotIn("rpm", rows[0])
                self.assertTrue(conn.closed and gps.started and gps.stopped)
            finally:
                os.chdir(original)

if __name__ == "__main__":
    unittest.main()
