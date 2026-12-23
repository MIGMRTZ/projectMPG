# projectMPG

Python tools for OBD/GPS recording and offline analysis. Fuel economy is an estimate, not a direct measurement. See `CALCULATIONS.md` for formulas and exclusions and `COACHING.md` for replay thresholds and limitations.

## Setup

Use Python 3.8 or newer. In the project directory, create and activate a virtual environment, then install the declared dependencies:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

`obd` and `pyserial` are needed for hardware collection; `matplotlib` is needed for plots. Analysis, simulation, and core automated tests use the standard library; the plot integration test is skipped without matplotlib. Installation and real hardware have not been validated on this machine.

## Reproduce without hardware

Run these commands from the project directory. The simulator writes a deterministic one-minute JSON recording with coordinates, altitude, speed and fuel rate. It is synthetic, not a measured trip.

```sh
python sim_drive.py --output simulated_drive.json
python analyze.py simulated_drive.json
python compare_drives.py --start 0 --end 30 simulated_drive.json
python climb_analysis.py simulated_drive.json --start 0 --end 30
python coach_test.py simulated_drive.json
python plot_elevation.py simulated_drive.json --output simulated_plot.png
python -m unittest -v test_analysis test_sensor_collection test_coaching test_reproducibility test_regression
```

Simulation and plots refuse to overwrite existing files; choose new names for repeated runs. `analyze.py` and `compare_drives.py` accept one or more recording paths; without paths they search `drive_2*.json`. Segment boundaries are inclusive elapsed seconds from the first valid timestamp. Plot defaults to a recording-specific PNG beside the input and uses the input name in its title. Points do not bridge missing samples. `coach_test.py` is an offline replay, not live driving guidance.

## Linux hardware recording

`log_drive.py` expects OBD on `/dev/rfcomm0` and GPS on `/dev/ttyACM0`. Install BlueZ's `rfcomm` tool, pair the adapter, and bind it to rfcomm0 before launch, for example `sudo rfcomm bind 0 XX:XX:XX:XX:XX:XX 1` with your actual adapter address. Plug in the GPS device. Follow your distribution's device-group or udev guidance so only intended users can read and write these devices; do not make them world-writable. Membership changes may require a new login. Check both device paths and the binding before use.

```sh
bash drive.sh --adapter XX:XX:XX:XX:XX:XX --python .venv/bin/python --output my_new_drive.json
```

The launcher checks the address, binding, interpreter, modules, and device access; it does not run sudo or change permissions. Without `--output`, the logger uses a timestamped name in the current directory. It refuses an existing output and periodically checkpoints readings; Ctrl-C ends the drive and saves. GPS errors are reported independently of vehicle readings. Verify sampling and recovery on the actual devices before relying on recordings.

## Script guide

- `first_log.py` and `sample.json`: small tutorial readings.
- `gps_test.py`: hardware GPS diagnostic, not an automated test.
- `test_analysis.py`, `test_sensor_collection.py`, `test_coaching.py`, `test_reproducibility.py`, `test_regression.py`: automated hardware-free tests.
- `analyze.py`, `compare_drives.py`, `climb_analysis.py`, `plot_elevation.py`: offline processing. Use `--help` for paths and options.
- `sim_drive.py`: deterministic simulator; `coach_test.py`: offline coaching replay (despite its name, not a unittest).
- `gps_nmea.py` and `sensor_collection.py`: reusable collection helpers.

See [TESTING.md](TESTING.md) for regression coverage and pending hardware validation.
