"""Record vehicle readings with recoverable checkpoints and independent GPS."""
from datetime import datetime
import json
import os
import signal
import tempfile
import time
from sensor_collection import GPSReader, read_obd

# Approximate gasoline model: stoichiometric air/fuel mass ratio and density.
# It is an estimate, not a fuel-flow sensor; actual mixture/density can vary.
AIR_FUEL_RATIO = 14.7
GRAMS_PER_POUND = 453.6
FUEL_POUNDS_PER_GALLON = 6.17
FUEL_MODEL = {"air_fuel_ratio": AIR_FUEL_RATIO,
              "grams_per_pound": GRAMS_PER_POUND,
              "fuel_pounds_per_gallon": FUEL_POUNDS_PER_GALLON}

def fuel_rate_gph(maf_gps):
    return maf_gps / AIR_FUEL_RATIO / GRAMS_PER_POUND / FUEL_POUNDS_PER_GALLON * 3600

def get_reading(connection, gps, commands):
    """Speed and MAF are required; unavailable optional fields are omitted."""
    started = time.time()
    fields, issues = read_obd(connection, commands)
    finished = time.time()
    if fields is None:
        return None, issues
    reading = {"timestamp": finished, "sample_started_at": started, **fields}
    # Keep raw MAF and the assumptions alongside the estimated rate for audit.
    reading["fuel_model"] = dict(FUEL_MODEL)
    reading["fuel_rate_gph"] = fuel_rate_gph(fields["maf_g_s"])
    try:
        reading.update(gps.snapshot())
    except Exception as exc:
        issues.append(f"GPS snapshot: {exc}")
    return reading, issues

def connect_obd(obd_module, should_stop, attempts=3):
    """Try a bounded number of connections and close unsuccessful handles."""
    for attempt in range(1, attempts + 1):
        if should_stop():
            return None
        connection = None
        try:
            connection = obd_module.OBD("/dev/rfcomm0")
            if connection.is_connected():
                return connection
            print(f"OBD connection attempt {attempt}/{attempts}: not connected")
        except Exception as exc:
            print(f"OBD connection attempt {attempt}/{attempts}: {exc}")
        if connection is not None:
            try:
                connection.close()
            except Exception as exc:
                print(f"OBD close failed: {exc}")
        if attempt < attempts and not should_stop():
            time.sleep(1)
    print("OBD unavailable after retries; check adapter, bind and ignition")
    return None
# Write a complete JSON checkpoint before replacing the previous one.
def write_checkpoint(filename, readings):
    directory = os.path.dirname(os.path.abspath(filename))
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as temp:
            temp_path = temp.name
            json.dump(readings, temp, indent=2)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp_path, filename)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
# Set up sensors, checkpoint during the drive, and clean up on shutdown.
def main(output=None):
    filename = output or f"drive_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f')}.json"
    # Refuse to start on an existing recording; checkpoints replace only this new drive.
    if os.path.lexists(filename):
        print(f'Refusing to overwrite existing recording: {filename}')
        return 1
    parent = os.path.dirname(os.path.abspath(filename))
    if not os.path.isdir(parent) or not os.access(parent, os.W_OK):
        print(f'Output directory is missing or not writable: {parent}')
        return 1
    import obd
    import serial

    drive_log = []
    saved_count = failed_count = 0
    last_checkpoint = None
    connection = gps = None
    gps_started = False
    stop_requested = False
    bad_streak = reconnects = 0
    last_issues = ()

    def request_stop(signum, frame):
        nonlocal stop_requested
        stop_requested = True
    previous_sigterm = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, request_stop)
    try:
        connection = connect_obd(obd, lambda: stop_requested)
        if connection is None:
            return
        gps = GPSReader(serial.Serial)
        gps.start()
        gps_started = True
        print("logger started - Ctrl-C to end drive and save")
        while not stop_requested:
            reading, issues = get_reading(connection, gps, obd.commands)
            issue_key = tuple(issues)
            if issue_key != last_issues:
                if issues:
                    print("Sensor issues: " + "; ".join(issues))
                elif last_issues:
                    print("Sensor responses recovered")
                last_issues = issue_key
            if reading is None:
                failed_count += 1
                bad_streak += 1
            else:
                drive_log.append(reading)
                bad_streak = reconnects = 0

            # Preserve the part 2 atomic checkpoint before attempting reconnects.
            if len(drive_log) > saved_count and (last_checkpoint is None or time.monotonic() - last_checkpoint >= 10):
                try:
                    write_checkpoint(filename, drive_log)
                    saved_count = len(drive_log)
                    last_checkpoint = time.monotonic()
                except Exception as exc:
                    print(f"checkpoint failed; previous checkpoint preserved: {exc}")
            if bad_streak >= 3 and not stop_requested:
                if reconnects >= 3:
                    print("OBD readings still unavailable after retries; ending drive")
                    break
                reconnects += 1
                print(f"Required OBD data missing; reconnecting ({reconnects}/3)")
                try:
                    connection.close()
                except Exception as exc:
                    print(f"OBD close failed: {exc}")
                connection = connect_obd(obd, lambda: stop_requested)
                if connection is None:
                    break
                bad_streak = 0
            if not stop_requested:
                time.sleep(1)
    except KeyboardInterrupt:
        print("\ndrive ended by driver")
    finally:
        if len(drive_log) > saved_count:
            try:
                write_checkpoint(filename, drive_log)
                saved_count = len(drive_log)
            except Exception as exc:
                print(f"final checkpoint failed; previous checkpoint preserved: {exc}")
        if gps_started:
            try:
                gps.stop()
            except Exception as exc:
                print(f"GPS shutdown failed: {exc}")
        if connection is not None:
            try:
                connection.close()
            except Exception as exc:
                print(f"OBD close failed: {exc}")
        signal.signal(signal.SIGTERM, previous_sigterm)
        if saved_count:
            print(f"drive complete: {saved_count} readings saved to {os.path.abspath(filename)}; {failed_count} failed; {len(drive_log) - saved_count} not saved")
        else:
            print(f"no recording written; {failed_count} readings failed; {len(drive_log)} not saved")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Record a drive with OBD and GPS.")
    parser.add_argument("--output", help="new JSON path (default: timestamped filename)")
    args = parser.parse_args()
    raise SystemExit(main(args.output))
