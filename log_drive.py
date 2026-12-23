import time
import json
from datetime import datetime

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

# Set up the hardware, collect a drive, and save it.
def main():
    import obd
    import serial

    # Connect to the OBD adapter and stop if it is unavailable.
    connection = obd.OBD("/dev/rfcomm0")
    if not connection.is_connected():
        print("no truck connection - check adapter, bind, ignition")
        exit()

    # Open the GPS serial port for location readings.
    gps_port = serial.Serial("/dev/ttyACM0", 9600, timeout=1)

    drive_log = []
    print("logger started - Ctrl-C to end drive and save")

    # Collect readings once per second until interrupted, skipping bad samples.
    try:
        while True:
            try:
                reading = get_reading(connection, gps_port, obd.commands)
                if reading is not None:
                    drive_log.append(reading)
            except Exception as e:
                print(f"skipped a bad reading: {e}")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\ndrive ended by driver")

    # Save the collected readings to a timestamped JSON file.
    filename = f"drive_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.json"
    with open(filename, "w") as f:
        json.dump(drive_log, f, indent=2)

    print(f"drive complete: {len(drive_log)} readings saved to {filename}")

# Run the logger only when this file is executed directly.
if __name__ == "__main__":
    main()    
