"""Compare selected elapsed-time segments with the whole recording."""
import argparse
from analyze import format_summary, summarize
from compare_drives import load_drive, segment

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filename", nargs="?", default="drive_2026-07-31_22-26-09.json")
    args = parser.parse_args()
    try:
        drive = load_drive(args.filename)
    except (OSError, ValueError) as exc:
        print(f"{args.filename}: could not read recording: {exc}")
        return
    for label, readings in (("climb 250-850s", segment(drive, 250, 850)),
                            ("whole drive", drive),
                            ("traffic 1250-1750s", segment(drive, 1250, 1750))):
        print(f"{label}: {len(readings)} readings; {format_summary(summarize(readings))}")

if __name__ == "__main__":
    main()
