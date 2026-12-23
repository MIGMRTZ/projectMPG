# Import helpers for JSON files, filename matching, and distance calculations.
import json
import glob
import math

# Print each reading's index, speed, and fuel rate in aligned columns.
def print_drive(drive_log):
    for i, reading in enumerate(drive_log):
        print(f"{i:3} {reading['speed_mph']:6.1f} mph {reading['fuel_rate_gph']:5.1f} gph")

# Find the largest timestamp gap and warn when a gap exceeds 1.5 seconds.
def max_gap(drive_log):
    biggest = 0
    for i in range(len(drive_log)):
        if i + 1 < len(drive_log):
            gap = drive_log[i + 1]["timestamp"] - drive_log[i]["timestamp"]
            if gap > biggest:
                biggest = gap
            if gap > 1.5:
                print("WARNING: DROPPED READING!")
    return biggest

# Count adjacent pairs where the later reading has a lower speed.
def count_slowdowns(drive_log):
    total = 0
    for i in range(len(drive_log)):
        if i + 1 < len(drive_log):
            if drive_log[i + 1]["speed_mph"] < drive_log[i]["speed_mph"]:
                total = total + 1
    return total

# Return the highest speed found in the drive log.
def top_speed(drive_log):
    top = drive_log[0]["speed_mph"]
    for reading in drive_log:
        if reading["speed_mph"] > top:
            top = reading["speed_mph"]
    return top

# Compute the arithmetic mean of the recorded speeds.
def avg_speed(drive_log):
    total = 0
    for reading in drive_log:
        total = total + reading["speed_mph"]
    return total / len(drive_log)

# Estimate gallons used by multiplying each fuel rate by the following time interval.
def total_fuel(drive_log):
    gallons = 0
    for i in range(len(drive_log)):
        if i + 1 < len(drive_log):
            gap_hours = ((drive_log[i + 1]["timestamp"] - drive_log[i]["timestamp"]) / 3600)
            gallons = gallons + drive_log[i]["fuel_rate_gph"] * gap_hours
    return gallons

# Sum great-circle distances between consecutive GPS points to estimate miles traveled.
def total_distance(drive_log):
    miles = 0
    points = []
    for reading in drive_log:
        if "lat" in reading:
            points.append((reading["lat"], reading["lon"]))
    for i in range(len(points) - 1):
        lat1, lon1 = math.radians(points[i][0]), math.radians(points[i][1])
        lat2, lon2 = math.radians(points[i + 1][0]), math.radians(points[i + 1][1])
        a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
        miles = miles + 2 * 3958.8 * math.asin(math.sqrt(a))
    return miles

# Load each matching drive file and print its speed, distance, fuel, and efficiency.
def main():
    drive_files = sorted(glob.glob("drive_2*.json"))

    for filename in drive_files:
        with open(filename, "r") as f:
            drive = json.load(f)
            miles = total_distance(drive)
            gallons = total_fuel(drive)
        print(f"{filename}: {avg_speed(drive):5.1f} mph avg   {miles:5.2f} mi   {gallons:.4f} gal   {miles/gallons:5.1f} mpg")

# Run the summary only when this file is executed directly.
if __name__ == "__main__":
    main()