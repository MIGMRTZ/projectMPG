"""Offline replay of terrain coaching from a completed recording.

This uses future recorded altitude. It is not live guidance: a live version
needs an available source of upcoming terrain and separate validation.
"""
import argparse
import json
from analyze import MAX_GAP_SECONDS, MAX_SPEED_MPH, field, number

LOOKAHEAD_SECONDS = 15.0
TARGET_TOLERANCE_SECONDS = 3.0
MIN_SPEED_MPH = 25.0
START_CHANGE_M = 5.0
KEEP_CHANGE_M = 3.0
COAST = "coast - dip ahead"
CLIMB = "hold speed - climb ahead"

def elevation_trend(drive_log, i, lookahead_seconds=LOOKAHEAD_SECONDS):
    """Compare current altitude with a fix 12-15s ahead by default.

    Select the latest valid altitude within the last three seconds of the
    bounded window. Never bridge an invalid, backward, duplicate or long-gap
    timestamp. Return None if the current or upcoming terrain is unavailable.
    """
    horizon = number(lookahead_seconds, 0)
    if not isinstance(drive_log, list) or not 0 <= i < len(drive_log) or not horizon:
        return None
    now = field(drive_log[i], "timestamp")
    altitude = field(drive_log[i], "altitude_m", -500, 10000)
    if now is None or altitude is None:
        return None
    target_start = max(0, horizon - TARGET_TOLERANCE_SECONDS)
    previous = now
    future_altitude = None
    for j in range(i + 1, len(drive_log)):
        reading = drive_log[j]
        t = field(reading, "timestamp")
        if t is None or t <= previous:
            break
        elapsed = t - now
        if elapsed > horizon:
            break
        if t - previous > MAX_GAP_SECONDS:
            break
        previous = t
        candidate = field(reading, "altitude_m", -500, 10000)
        if elapsed >= target_start and candidate is not None:
            future_altitude = candidate
    return None if future_altitude is None else future_altitude - altitude

def choose_advice(speed, trend, current_state):
    """Return (new state, reason), with hysteresis and direct reversal.

    Missing terrain or speed and low speed clear advice. From neutral, a
    change of +/-5 m starts advice. Existing advice persists to +/-3 m,
    clears inside that band, and reverses directly at the opposite 5 m.
    """
    speed = number(speed, 0, MAX_SPEED_MPH)
    trend = number(trend)
    if speed is None:
        return None, "speed unavailable"
    if speed < MIN_SPEED_MPH:
        return None, "speed below 25 mph"
    if trend is None:
        return None, "terrain unavailable in lookahead window"
    if trend <= -START_CHANGE_M:
        return COAST, "dip"
    if trend >= START_CHANGE_M:
        return CLIMB, "climb"
    if current_state == COAST and trend <= -KEEP_CHANGE_M:
        return COAST, "dip continues"
    if current_state == CLIMB and trend >= KEEP_CHANGE_M:
        return CLIMB, "climb continues"
    return None, "terrain change below threshold"

def decision_detail(drive_log, i, current_state, lookahead_seconds=LOOKAHEAD_SECONDS):
    if not isinstance(drive_log, list) or not 0 <= i < len(drive_log):
        return None, "reading unavailable"
    speed = field(drive_log[i], "speed_mph", 0, MAX_SPEED_MPH)
    trend = elevation_trend(drive_log, i, lookahead_seconds)
    return choose_advice(speed, trend, current_state)

def coaching_decision(drive_log, i, current_state, lookahead_seconds=LOOKAHEAD_SECONDS):
    """Compatibility helper returning only the new state."""
    return decision_detail(drive_log, i, current_state, lookahead_seconds)[0]

def replay_transitions(drive_log):
    """Evaluate every recorded reading and yield every state change."""
    state = None
    previous_time = None
    for i, reading in enumerate(drive_log):
        now = field(reading, "timestamp")
        discontinuity = (now is None or
                         (previous_time is not None and
                          (now <= previous_time or now - previous_time > MAX_GAP_SECONDS)))
        if discontinuity:
            new_state, reason = None, "invalid or discontinuous timestamp"
        else:
            new_state, reason = decision_detail(drive_log, i, state)
        if new_state != state:
            yield {"index": i, "timestamp": now,
                   "previous": state, "state": new_state, "reason": reason}
        state = new_state
        previous_time = now

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filename", nargs="?", default="drive_2026-08-15_15-25-55.json")
    args = parser.parse_args()
    try:
        with open(args.filename) as f:
            drive = json.load(f)
        if not isinstance(drive, list):
            raise ValueError("recording must be a list of readings")
    except (OSError, ValueError) as exc:
        print(f"Could not read recording: {exc}")
        return
    print("Offline replay only; not live guidance. Initial state: no current advice.")
    if not drive:
        print("No readings to replay.")
        return
    origin = next((t for r in drive if (t := field(r, "timestamp")) is not None), None)
    for event in replay_transitions(drive):
        t = event["timestamp"]
        elapsed = "time unavailable" if t is None or origin is None else f"{t - origin:.1f}s"
        state = event["state"] or "no current advice"
        print(f"reading {event['index']} ({elapsed}): {state} ({event['reason']})")

if __name__ == "__main__":
    main()
