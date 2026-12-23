# Import JSON tools and the reusable slowdown counter.
import json
from analyze import count_slowdowns

# Keep the tutorial dormant on import; run it only as a script.
def main():
    # Announce that the logger script has started.
    print("logger starting")

    # Create and print one sample reading with time, speed, and fuel rate.
    reading = {
        "timestamp": 1.0,
        "speed_mph": 62.0,
        "fuel_rate_gph": 2.3
    }
    print(reading)

    # Compare identical strings to show that single and double quotes are equivalent.
    print("speed_mph" == 'speed_mph')

    # Convert the reading to indented JSON and print it in a readable format.
    print(json.dumps(reading, indent=2))

    # Build a sample drive log as an ordered list of reading dictionaries.
    drive_log = [
        {"timestamp": 1.0, "speed_mph": 62.0, "fuel_rate_gph": 2.3},
        {"timestamp": 2.0, "speed_mph": 65.5, "fuel_rate_gph": 2.6},
        {"timestamp": 3.0, "speed_mph": 58.1, "fuel_rate_gph": 1.4}
    ]

    # Print the time and speed of readings with fuel use above 2.0 gallons per hour.
    for reading in drive_log:
        if reading["fuel_rate_gph"] > 2.0:
            print(reading["timestamp"], reading["speed_mph"])

    # Look ahead to print the next speed and warn when it is lower than the current speed.
    for i in range(len(drive_log)):
        current = drive_log[i]
        if i + 1 < len(drive_log):
            upcoming = drive_log[i + 1]
            print(current["timestamp"], "-> next speed will be", upcoming ["speed_mph"])
            if upcoming["speed_mph"] < current["speed_mph"]:
                print("slowing ahead")

    # Use the imported function to count slowdowns in the log and print the result.
    warnings = count_slowdowns(drive_log)
    print("slowdowns detected:", warnings)

    # Write the drive log to drive_log.json as indented JSON, replacing any existing file.
    with open("drive_log.json", "w") as f:
        json.dump(drive_log, f, indent=2)

    # Read the JSON file back into a Python object and print the number of readings.
    with open("drive_log.json", "r") as f:
        loaded = json.load(f)

    print("readings loaded from disk", len(loaded))



if __name__ == "__main__":
    main()
