import time
import json
from datetime import datetime
import os
import signal
import tempfile

# Convert NMEA degrees and minutes to signed decimal degrees.
def nmea_to_degrees(raw, hemisphere):
    dot = raw.index(".")
    degrees = float(raw[:dot - 2])
    minutes = float(raw[dot - 2:])
    result = degrees + minutes / 60
    if hemisphere == "S" or hemisphere == "W":
        result = -result
    return result

# Add valid RMC position and speed or GGA altitude to the fix.
def parse_gps_line(line, fix):
    fields = line.split(",")
    if "RMC" in line and fields[2] == "A":
        fix["lat"] = nmea_to_degrees(fields[3], fields[4])
        fix["lon"] = nmea_to_degrees(fields[5], fields[6])
        fix["gps_speed_mph"] = float(fields[7]) * 1.15078
    if "GGA" in line and fields[6] != "0" and fields[9] != "":
        try:
            fix["altitude_m"] = float(fields[9])
        except ValueError:
            pass
        

# Read up to ten GPS sentences, preferring a fix with altitude.
def get_gps_fix(gps_port):
    fix = {}
    for attempt in range(10):
        line = gps_port.readline().decode("ascii", errors = "replace"). strip()
        parse_gps_line(line, fix)
        if "lat" in fix and "altitude_m" in fix:
            return fix
    if "lat" in fix:
        return fix
    return None

# Estimate gallons per hour from mass air flow.
def fuel_rate_gph(maf_gps):
    return (maf_gps / 14.7) / 453.6 / 6.17 * 3600

# Query vehicle sensors and combine their values with a GPS fix.
def get_reading(connection, gps_port, commands):
    speed = connection.query(commands.SPEED)
    rpm = connection.query(commands.RPM)
    load = connection.query(commands.ENGINE_LOAD)
    maf = connection.query(commands.MAF)

    # Skip a sample if speed or mass air flow is missing.
    if speed.is_null() or maf.is_null():
        return None

    # Estimate fuel flow from the mass air flow measurement.
    maf_gps = maf.value.magnitude
    fuel_gph = fuel_rate_gph(maf_gps)

    # Package the timestamp and vehicle values into one reading.
    reading = {
        "timestamp": time.time(),
        "speed_mph": speed.value.to("mph").magnitude,
        "rpm": rpm.value.magnitude,
        "engine_load": load.value.magnitude,
        "maf_g_s": maf_gps,
        "fuel_rate_gph": fuel_gph
    }

    # Merge a GPS fix when one is available.
    gps = get_gps_fix(gps_port)
    if gps is not None:
        reading.update(gps)

    return reading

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
# Set up hardware, checkpoint the drive, and clean up on exit.
def main():
    import obd
    import serial

    filename = f"drive_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f')}.json"
    drive_log = []
    saved_count = 0
    failed_count = 0
    last_checkpoint = None
    connection = None
    gps_port = None
    stop_requested = False

    def request_stop(signum, frame):
        nonlocal stop_requested
        stop_requested = True
    previous_sigterm = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, request_stop)
    try:
        connection = obd.OBD("/dev/rfcomm0")
        if not connection.is_connected():
            print("no truck connection - check adapter, bind, ignition")
            return
        gps_port = serial.Serial("/dev/ttyACM0", 9600, timeout=1)
        print("logger started - Ctrl-C to end drive and save")
        while not stop_requested:
            try:
                reading = get_reading(connection, gps_port, obd.commands)
                if reading is None:
                    failed_count += 1
                else:
                    drive_log.append(reading)
            except Exception as e:
                failed_count += 1
                print(f"skipped a bad reading: {e}")
            if len(drive_log) > saved_count and (last_checkpoint is None or time.monotonic() - last_checkpoint >= 10):
                try:
                    write_checkpoint(filename, drive_log)
                    saved_count = len(drive_log)
                    last_checkpoint = time.monotonic()
                except Exception as e:
                    print(f"checkpoint failed; previous checkpoint preserved: {e}")
            if not stop_requested:
                time.sleep(1)
    except KeyboardInterrupt:
        print("\ndrive ended by driver")
    finally:
        if len(drive_log) > saved_count:
            try:
                write_checkpoint(filename, drive_log)
                saved_count = len(drive_log)
            except Exception as e:
                print(f"final checkpoint failed; previous checkpoint preserved: {e}")
        for resource in (gps_port, connection):
            if resource is not None:
                try:
                    resource.close()
                except Exception as e:
                    print(f"could not close connection: {e}")
        signal.signal(signal.SIGTERM, previous_sigterm)
        if saved_count:
            print(f"drive complete: {saved_count} readings saved to {os.path.abspath(filename)}; {failed_count} failed; {len(drive_log) - saved_count} not saved")
        else:
            print(f"no recording written; {failed_count} readings failed; {len(drive_log)} not saved")
if __name__ == "__main__":
    main()
    