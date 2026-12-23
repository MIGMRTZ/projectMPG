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
    import argparse
    import math
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", nargs="*", help="JSON paths (default: drive_2*.json)")
    parser.add_argument("--start", type=float, default=0, help="segment start in elapsed seconds")
    parser.add_argument("--end", type=float, default=600, help="segment end in elapsed seconds")
    args = parser.parse_args()
    if not (math.isfinite(args.start) and math.isfinite(args.end) and 0 <= args.start < args.end):
        parser.error("segment requires finite 0 <= start < end")
    files = args.recordings or sorted(glob.glob("drive_2*.json"))
    if not files:
        parser.exit(1, "No recordings found; supply a JSON path.\n")
    failed = False
    for filename in files:
        try:
            drive = load_drive(filename)
        except (OSError, ValueError) as exc:
            failed = True
            print(f"{filename}: could not read recording: {exc}")
            continue
        print(f"{filename} whole drive: {format_summary(drive_stats(drive))}")
        selected = segment(drive, args.start, args.end)
        print(f"{filename} segment {args.start:g}-{args.end:g}s: {format_summary(drive_stats(selected))}")
    return int(failed)

if __name__ == "__main__":
    raise SystemExit(main())
