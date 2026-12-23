"""Generate a deterministic, hardware-free recording for the normal workflow."""
import argparse
import json
from pathlib import Path

def simulated_drive():
    """One minute at 1 Hz; rising then falling altitude exercises both advice states."""
    rows = []
    for second in range(61):
        altitude = 100 + (second if second <= 30 else 60 - second)
        rows.append({
            "timestamp": 1700000000 + second,
            "speed_mph": 50.0,
            "fuel_rate_gph": 2.0,
            "lat": round(32.8 + second * 0.0001, 6),
            "lon": round(-96.8 + second * 0.0001, 6),
            "altitude_m": float(altitude),
        })
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="simulated_drive.json", help="new JSON recording path")
    args = parser.parse_args()
    try:
        # Exclusive creation prevents a simulation from replacing a real recording.
        with Path(args.output).open("x", encoding="utf-8") as f:
            json.dump(simulated_drive(), f, indent=2)
            f.write("\n")
    except OSError as exc:
        parser.exit(1, f"Could not create {args.output}: {exc}\n")
    print(f"Saved 61 deterministic readings to {args.output}")

if __name__ == "__main__":
    main()
