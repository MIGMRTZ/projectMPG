"""Compare whole recordings and their first ten minutes."""
import glob
import json
from analyze import field, format_summary, summarize

def load_drive(filename):
    with open(filename) as f:
        drive = json.load(f)
    if not isinstance(drive, list):
        raise ValueError("recording must be a list of readings")
    return drive

def segment(drive_log, start_sec, end_sec):
    """Select by elapsed time from the first valid timestamp, without sorting."""
    if not isinstance(drive_log, list):
        return []
    start = next((t for r in drive_log if (t := field(r, "timestamp")) is not None), None)
    if start is None:
        return []
    # Keep out-of-window or invalid entries as barriers between selected points.
    selected = [i for i, r in enumerate(drive_log)
                if (t := field(r, "timestamp")) is not None
                and start_sec <= t - start <= end_sec]
    if not selected:
        return []
    selected_set = set(selected)
    return [drive_log[i] if i in selected_set else {}
            for i in range(selected[0], selected[-1] + 1)]

def drive_stats(drive_log):
    return summarize(drive_log)

def main():
    files = sorted(glob.glob("drive_2*.json"))
    if not files:
        print("No drive recordings found")
    for filename in files:
        try:
            drive = load_drive(filename)
        except (OSError, ValueError) as exc:
            print(f"{filename}: could not read recording: {exc}")
            continue
        print(f"{filename} whole drive: {format_summary(drive_stats(drive))}")
        print(f"{filename} first 10 minutes: {format_summary(drive_stats(segment(drive, 0, 600)))}")

if __name__ == "__main__":
    main()
