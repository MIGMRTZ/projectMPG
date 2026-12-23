"""Compare a selected elapsed-time segment with the whole recording."""
import argparse
import math
from analyze import format_summary, summarize
from compare_drives import load_drive, segment

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filename", help="JSON recording path")
    parser.add_argument("--start", type=float, default=250, help="segment start in elapsed seconds")
    parser.add_argument("--end", type=float, default=850, help="segment end in elapsed seconds")
    args = parser.parse_args()
    if not (math.isfinite(args.start) and math.isfinite(args.end) and 0 <= args.start < args.end):
        parser.error("segment requires finite 0 <= start < end")
    try:
        drive = load_drive(args.filename)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{args.filename}: could not read recording: {exc}\n")
    selected = segment(drive, args.start, args.end)
    for label, readings in ((f"segment {args.start:g}-{args.end:g}s", selected), ("whole drive", drive)):
        print(f"{label}: {len(readings)} readings; {format_summary(summarize(readings))}")

if __name__ == "__main__":
    main()
