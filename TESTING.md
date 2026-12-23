# Regression testing

Run from the project directory after the setup in README.md:

```sh
python -m unittest -v test_regression test_reproducibility test_analysis test_sensor_collection test_coaching
```

The tests use temporary files and mocked sensors; they do not require a vehicle. Matplotlib is needed for the plotting and complete checkpoint-to-plot integration tests. If it is absent, those tests report skips rather than passes. Install the dependencies described in README.md to run the full suite.

## Coverage

- `test_regression.py` checks quiet imports with common work-starting effects blocked, preserves a sentinel recording, checks an interruption before atomic checkpoint replacement, and runs a deterministic simulated recording through checkpoint storage, analysis, plotting and offline coaching.
- `test_sensor_collection.py` covers required and optional OBD values, GPS validation and freshness, bounded reconnects, temporary disconnects, checkpoint replacement failure and graceful interruption with fake devices.
- `test_analysis.py` checks known intervals and weighted speed, empty data, zero consumption, invalid measurements and timestamp gaps. `CALCULATIONS.md` describes the model and exclusions.
- `test_coaching.py` covers bounded lookahead, thresholds, reversals, missing data and clear transitions. Coaching is offline replay, not a live driving instruction.
- `test_reproducibility.py` checks simulator determinism, paths and segment CLIs, launcher validation, plot output and overwrite refusal.

These tests cannot establish actual adapter behavior, timing under load, filesystem durability after power loss, GPS reception, or vehicle-specific accuracy.

## Hardware validation still needed

The automated run was hardware-free; sampling and recovery on the actual adapter and GPS have not been verified. On the intended device, use a new disposable recording and keep existing recordings separate. With the vehicle safely stationary, check setup and device permissions, collect samples, and inspect timestamps, vehicle values, GPS freshness and reported errors. Exercise a temporary sensor disconnect and reconnection under controlled conditions; confirm vehicle readings continue when GPS is unavailable and bounded errors are visible. Stop normally and verify the JSON is readable and contains the checkpointed samples. For interruption recovery, use a disposable test recording, stop the logger during collection, and inspect the last complete checkpoint; do not assume unsaved samples survived. Record device versions, sampling intervals and outcomes before relying on hardware results.
