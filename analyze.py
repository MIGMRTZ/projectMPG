"""Offline summaries using explicitly matched speed and fuel intervals."""
import glob
import json
import math

# Do not bridge missing samples, duplicate/backward clocks, or long gaps.
MAX_GAP_SECONDS = 10.0
# Conservative passenger-vehicle sanity limits; outliers are excluded.
MAX_SPEED_MPH = 250.0
MAX_FUEL_GPH = 100.0

def number(value, minimum=None, maximum=None):
    """Return a finite numeric measurement in range, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except (OverflowError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    if minimum is not None and value < minimum:
        return None
    if maximum is not None and value > maximum:
        return None
    return value

def field(reading, key, minimum=None, maximum=None):
    if not isinstance(reading, dict):
        return None
    return number(reading.get(key), minimum, maximum)

def interval_seconds(a, b):
    """Only adjacent, strictly increasing times within the gap limit count."""
    t0 = field(a, "timestamp")
    t1 = field(b, "timestamp")
    if t0 is None or t1 is None:
        return None
    dt = t1 - t0
    return dt if 0 < dt <= MAX_GAP_SECONDS else None

def summarize(drive_log):
    """Estimate distance and fuel over exactly the same valid intervals.
    
    Left-sample speed and estimated GPH cover the same pair of times.
    Excluded intervals are reported rather than bridged. Zero distance with
    positive fuel is 0 MPG; missing coverage or zero fuel is unavailable.
    """
    drive_log = drive_log if isinstance(drive_log, list) else []
    miles = gallons = covered = 0.0
    matched = rejected = 0
    reasons = {"time": 0, "speed": 0, "fuel": 0}
    speed_sum = speed_seconds = 0.0
    for a, b in zip(drive_log, drive_log[1:]):
        dt = interval_seconds(a, b)
        speed = field(a, "speed_mph", 0, MAX_SPEED_MPH)
        if dt is not None and speed is not None:
            speed_sum += speed * dt
            speed_seconds += dt
        rate = field(a, "fuel_rate_gph", 0, MAX_FUEL_GPH)
        if dt is None or speed is None or rate is None:
            rejected += 1
            reason = "time" if dt is None else "speed" if speed is None else "fuel"
            reasons[reason] += 1
            continue
        miles += speed * dt / 3600
        gallons += rate * dt / 3600
        covered += dt
        matched += 1
    if not matched:
        status = "unavailable: no valid matched speed/fuel intervals"
        miles = gallons = mpg = None
    elif gallons <= 0:
        status = "unavailable: estimated fuel is zero"
        mpg = None
    else:
        status = "estimated"
        mpg = miles / gallons
    return {"miles": miles, "gallons": gallons, "mpg": mpg,
            "status": status, "distance_method": "OBD speed integration, left sample",
            "matched_intervals": matched, "excluded_intervals": rejected,
            "covered_seconds": covered, "exclusion_reasons": reasons,
            "avg_speed": speed_sum / speed_seconds if speed_seconds else None}

def total_distance(drive_log):
    """Matched speed-integrated distance, or None when no comparable coverage exists."""
    return summarize(drive_log)["miles"]

def total_fuel(drive_log):
    """Estimated fuel over the same intervals as total_distance."""
    return summarize(drive_log)["gallons"]

def avg_speed(drive_log):
    """Time-weighted mean speed over valid timestamp/speed intervals."""
    return summarize(drive_log)["avg_speed"]

def top_speed(drive_log):
    speeds = [field(r, "speed_mph", 0, MAX_SPEED_MPH) for r in drive_log]
    return max((s for s in speeds if s is not None), default=None)

def count_decreasing_samples(drive_log):
    """Count adjacent decreases, not distinct deceleration events."""
    count = 0
    for a, b in zip(drive_log, drive_log[1:]):
        first, second = field(a, "speed_mph", 0, MAX_SPEED_MPH), field(b, "speed_mph", 0, MAX_SPEED_MPH)
        if interval_seconds(a, b) is not None and first is not None and second is not None and second < first:
            count += 1
    return count

# Preserve the old public name for first_log.py.
count_slowdowns = count_decreasing_samples

def max_gap(drive_log):
    gaps = []
    for a, b in zip(drive_log, drive_log[1:]):
        t0, t1 = field(a, "timestamp"), field(b, "timestamp")
        if t0 is not None and t1 is not None and t1 > t0:
            gaps.append(t1 - t0)
    biggest = max(gaps, default=0)
    if biggest > MAX_GAP_SECONDS:
        print(f"Warning: gap {biggest:.1f}s exceeds {MAX_GAP_SECONDS:g}s; interval excluded")
    return biggest

def print_drive(drive_log):
    for i, reading in enumerate(drive_log):
        speed = field(reading, "speed_mph", 0, MAX_SPEED_MPH)
        rate = field(reading, "fuel_rate_gph", 0, MAX_FUEL_GPH)
        print(f"{i:3} speed={display(speed, 'mph')} estimated fuel rate={display(rate, 'gph')}")

def display(value, unit):
    return "unavailable" if value is None else f"{value:.4g} {unit}"

def format_summary(stats):
    reasons = stats["exclusion_reasons"]
    return (f"{display(stats['avg_speed'], 'mph')} time-weighted avg; "
            f"{display(stats['miles'], 'mi')} ({stats['distance_method']}); "
            f"{display(stats['gallons'], 'gal')} estimated fuel; "
            f"{display(stats['mpg'], 'mpg')} estimated MPG ({stats['status']}); "
            f"{stats['matched_intervals']} matched ({stats['covered_seconds']:.1f}s), "
            f"{stats['excluded_intervals']} excluded "
            f"(time/speed/fuel: {reasons['time']}/{reasons['speed']}/{reasons['fuel']})")

def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", nargs="*", help="JSON paths (default: drive_2*.json)")
    args = parser.parse_args()
    files = args.recordings or sorted(glob.glob("drive_2*.json"))
    if not files:
        parser.exit(1, "No recordings found; supply a JSON path.\n")
    failed = False
    for filename in files:
        try:
            with open(filename, encoding="utf-8") as f:
                drive = json.load(f)
            if not isinstance(drive, list):
                raise ValueError("recording must be a list of readings")
            print(f"{filename}: {format_summary(summarize(drive))}")
        except (OSError, ValueError) as exc:
            failed = True
            print(f"{filename}: could not read recording: {exc}")
    return int(failed)

if __name__ == "__main__":
    raise SystemExit(main())
