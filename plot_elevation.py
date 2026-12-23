"""Plot a recording's altitude and speed against elapsed time."""
import argparse
from pathlib import Path
from analyze import MAX_SPEED_MPH, field
from compare_drives import load_drive

def series(drive):
    """Keep valid samples only; never invent values for missing readings."""
    origin = next((field(row, "timestamp") for row in drive if field(row, "timestamp") is not None), None)
    if origin is None:
        return [], [], [], []
    alt_t, alt, speed_t, speed = [], [], [], []
    for row in drive:
        t = field(row, "timestamp")
        if t is None:
            continue
        a = field(row, "altitude_m", -500, 10000)
        v = field(row, "speed_mph", 0, MAX_SPEED_MPH)
        if a is not None:
            alt_t.append(t - origin)
            alt.append(a)
        if v is not None:
            speed_t.append(t - origin)
            speed.append(v)
    return alt_t, alt, speed_t, speed

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", help="JSON recording path")
    parser.add_argument("--output", help="new PNG path (default: <recording>_elevation_speed.png)")
    args = parser.parse_args()
    source = Path(args.recording)
    output = Path(args.output) if args.output else source.with_name(source.stem + "_elevation_speed.png")
    if output.suffix.lower() != ".png":
        parser.error("output must be a PNG path")
    try:
        drive = load_drive(source)
        alt_t, alt, speed_t, speed = series(drive)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Could not read {source}: {exc}\n")
    if not alt and not speed:
        parser.exit(1, "No valid time/altitude or speed samples to plot.\n")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        parser.exit(1, "Plotting requires matplotlib; see README.md.\n")
    fig, ax = plt.subplots()
    # Scatter avoids drawing a continuous line across missing samples or time gaps.
    ax.scatter(alt_t, alt, color="tab:blue", s=8, label="altitude")
    ax.set_xlabel("seconds into drive")
    ax.set_ylabel("altitude (m)", color="tab:blue")
    ax2 = ax.twinx()
    ax2.scatter(speed_t, speed, color="tab:red", s=8, label="speed")
    ax2.set_ylabel("speed (mph)", color="tab:red")
    ax.set_title(f"Elevation vs. speed {source.name}")
    fig.tight_layout()
    try:
        # Exclusive create protects existing plots and recordings.
        with output.open("xb") as f:
            fig.savefig(f, format="png")
    except OSError as exc:
        parser.exit(1, f"Could not create {output}: {exc}\n")
    finally:
        plt.close(fig)
    print(f"Saved {output}")

if __name__ == "__main__":
    main()
