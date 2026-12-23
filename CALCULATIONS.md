# Calculation policy

`analyze.py`, `compare_drives.py`, and `climb_analysis.py` report estimates, not measured fuel consumption. Distance is integrated from OBD speed rather than GPS: the left sample's mph is held constant to the following timestamp. Estimated GPH from the same left sample covers that exact interval. MPG is the sum of matched miles divided by the sum of matched gallons. A stationary interval with positive fuel gives zero MPG; no valid matched interval or zero estimated fuel gives unavailable MPG, not zero. The output names the method and counts exclusions.

Only adjacent readings are considered; missing entries are never bridged. Timestamps must be finite numeric seconds and strictly increase by at most 10 seconds. Duplicate or backward timestamps and longer gaps exclude that pair. Speed must be finite and between 0 and 250 mph; estimated fuel rate must be finite and between 0 and 100 GPH. These conservative passenger-vehicle limits and `MAX_GAP_SECONDS` are constants in `analyze.py` and may need calibration for other vehicles or sampling rates. Exclusions are grouped by the first failing condition (time, speed, fuel). They can make a partial result unrepresentative of the full drive.

Average speed is time-weighted over valid timestamp/speed intervals, independently of fuel coverage. `count_decreasing_samples` counts adjacent valid speed decreases, not distinct braking events; `count_slowdowns` remains an alias for compatibility.

The logger estimates gallons per hour from mass airflow in grams per second, assuming an air/fuel mass ratio of 14.7, 453.6 grams per pound, and 6.17 pounds of gasoline per gallon. New readings retain `maf_g_s` and the `fuel_model` parameters alongside `fuel_rate_gph`. Actual mixture and fuel density vary, so fuel and MPG are estimates. Older recordings may not contain the raw airflow or model parameters.

Run `python3 -m unittest -v test_analysis test_sensor_collection` for hardware-free regression tests. Real vehicle and GPS behavior still requires hardware validation.
