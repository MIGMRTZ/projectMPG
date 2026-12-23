"""Independent GPS sampling and defensive OBD response handling."""
import math
import threading
import time
from gps_nmea import GPSFix

class GPSReader:
    """Own the serial port on a background thread; never block an OBD sample."""
    def __init__(self, serial_factory, path="/dev/ttyACM0", attempts=3):
        self.factory = serial_factory
        self.path = path
        self.attempts = attempts
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.fix = GPSFix()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()

    def snapshot(self):
        with self.lock:
            return self.fix.snapshot(time.monotonic())

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=2)
        if self.thread.is_alive():
            print("GPS reader did not stop promptly")

    def _run(self):
        failures = 0
        last_warning = 0
        while not self.stop_event.is_set() and failures < self.attempts:
            port = None
            try:
                port = self.factory(self.path, 9600, timeout=0.5)
                connected_at = last_data = time.monotonic()
                while not self.stop_event.is_set():
                    raw = port.readline()
                    now = time.monotonic()
                    if not raw:
                        if now - last_data > 10:
                            raise TimeoutError("no GPS data for 10 seconds")
                        continue
                    last_data = now
                    if now - connected_at >= 10:
                        failures = 0
                    try:
                        line = raw.decode("ascii").strip()
                    except UnicodeDecodeError:
                        line = ""
                    with self.lock:
                        accepted = self.fix.feed(line, now, time.time())
                    if not accepted and (not line or "RMC" in line or "GGA" in line):
                        if now - last_warning >= 30:
                            print("GPS sentence invalid or no fix; vehicle logging continues")
                            last_warning = now
            except Exception as exc:
                failures += 1
                with self.lock:
                    self.fix.clear()
                print(f"GPS error ({failures}/{self.attempts}): {exc}")
            finally:
                if port is not None:
                    try:
                        port.close()
                    except Exception as exc:
                        print(f"GPS close failed: {exc}")
            if failures and not self.stop_event.is_set():
                self.stop_event.wait(1)
        if failures >= self.attempts:
            print("GPS unavailable after retries; vehicle logging continues")

def read_obd(connection, commands):
    """Return required speed/MAF and available optional values, plus diagnostics.
    Missing optional fields are omitted, consistently with unavailable GPS fields.
    """
    fields, issues, measured_at = {}, [], {}
    specs = (("speed_mph", "SPEED", "mph"), ("maf_g_s", "MAF", None),
             ("rpm", "RPM", None), ("engine_load", "ENGINE_LOAD", None))
    for key, name, unit in specs:
        try:
            response = connection.query(getattr(commands, name))
            if response is None or response.is_null() or response.value is None:
                raise ValueError("no response")
            value = response.value.to(unit) if unit else response.value
            number = float(value.magnitude)
            if not math.isfinite(number) or number < 0 or (key == "engine_load" and number > 100):
                raise ValueError("out of range")
            fields[key] = number
            measured_at[key] = time.time()
        except Exception as exc:
            issues.append(f"{name}: {exc}")
    if "speed_mph" not in fields or "maf_g_s" not in fields:
        return None, issues
    # Record when each response was observed, not a nominal loop time.
    fields['measurement_times'] = measured_at
    return fields, issues
