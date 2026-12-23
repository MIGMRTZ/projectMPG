"""Validated NMEA fixes shared by the logger and GPS diagnostic."""
import math
import re

def _number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite NMEA number")
    return number

def _utc(value):
    if not re.fullmatch(r"[0-9]{6}(?:\.[0-9]+)?", value):
        raise ValueError("invalid UTC time")
    hour, minute, second = int(value[:2]), int(value[2:4]), _number(value[4:])
    if hour > 23 or minute > 59 or not 0 <= second < 60:
        raise ValueError("invalid UTC time")
    return hour * 3600 + minute * 60 + second

def _coordinate(raw, hemisphere, latitude):
    digits = 2 if latitude else 3
    allowed = ("N", "S") if latitude else ("E", "W")
    if hemisphere not in allowed or not re.fullmatch(rf"[0-9]{{{digits + 2}}}(?:\.[0-9]+)?", raw):
        raise ValueError("invalid coordinate")
    degrees = int(raw[:digits])
    minutes = _number(raw[digits:])
    limit = 90 if latitude else 180
    if not 0 <= minutes < 60 or degrees > limit or (degrees == limit and minutes != 0):
        raise ValueError("coordinate out of range")
    result = degrees + minutes / 60
    return -result if hemisphere in ("S", "W") else result

def parse_sentence(line):
    """Return a validated RMC/GGA fix, None for other sentences, or raise ValueError."""
    if isinstance(line, bytes):
        try:
            line = line.decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("non-ASCII NMEA sentence") from exc
    line = line.strip()
    if not line.startswith("$") or len(line) > 256 or line.count("*") != 1:
        raise ValueError("invalid NMEA framing")
    body, checksum = line[1:].split("*")
    if len(checksum) != 2:
        raise ValueError("invalid NMEA checksum")
    try:
        expected = int(checksum, 16)
    except ValueError as exc:
        raise ValueError("invalid NMEA checksum") from exc
    actual = 0
    for char in body:
        if ord(char) > 127:
            raise ValueError("non-ASCII NMEA sentence")
        actual ^= ord(char)
    if actual != expected:
        raise ValueError("NMEA checksum mismatch")
    fields = body.split(",")
    name = fields[0]
    if len(name) != 5 or not name.isalnum():
        raise ValueError("invalid sentence type")
    kind = name[-3:]
    if kind not in ("RMC", "GGA"):
        return None
    if len(fields) < (10 if kind == "RMC" else 11):
        raise ValueError("short NMEA sentence")
    utc = _utc(fields[1])
    if kind == "RMC":
        if fields[2] != "A":
            raise ValueError("RMC has no valid fix")
        fix = {"kind": kind, "utc": utc, "lat": _coordinate(fields[3], fields[4], True),
               "lon": _coordinate(fields[5], fields[6], False)}
        if fields[7]:
            speed = _number(fields[7])
            if speed < 0:
                raise ValueError("negative GPS speed")
            fix["gps_speed_mph"] = speed * 1.15078
        return fix
    try:
        quality = int(fields[6])
    except ValueError as exc:
        raise ValueError("invalid GGA fix quality") from exc
    if quality <= 0:
        raise ValueError("GGA has no valid fix")
    fix = {"kind": kind, "utc": utc, "lat": _coordinate(fields[2], fields[3], True),
           "lon": _coordinate(fields[4], fields[5], False)}
    if fields[9]:
        if fields[10] != "M":
            raise ValueError("GGA altitude is not in metres")
        fix["altitude_m"] = _number(fields[9])
    return fix

class GPSFix:
    """Keep only fresh position and altitude from compatible fix times."""
    def __init__(self, max_age=5.0, time_tolerance=1.0):
        self.max_age = max_age
        self.time_tolerance = time_tolerance
        self.clear()

    def clear(self):
        self.rmc = None
        self.gga = None

    def feed(self, line, monotonic, wall_time):
        try:
            fix = parse_sentence(line)
        except (ValueError, TypeError):
            self.clear()
            return False
        if fix is None:
            return False
        fix["received_mono"] = monotonic
        fix["received_at"] = wall_time
        if fix["kind"] == "RMC":
            self.rmc = fix
        else:
            self.gga = fix
        return True

    def snapshot(self, now):
        rmc, gga = self.rmc, self.gga
        if rmc is None or not 0 <= now - rmc["received_mono"] <= self.max_age:
            return {}
        result = {key: rmc[key] for key in ("lat", "lon", "gps_speed_mph") if key in rmc}
        result["gps_utc_seconds"] = rmc["utc"]
        result["gps_received_at"] = rmc["received_at"]
        if gga is not None and 0 <= now - gga["received_mono"] <= self.max_age:
            delta = abs(rmc["utc"] - gga["utc"])
            delta = min(delta, 86400 - delta)
            same_place = abs(rmc["lat"] - gga["lat"]) < 0.001 and abs(rmc["lon"] - gga["lon"]) < 0.001
            if delta <= self.time_tolerance and same_place and "altitude_m" in gga:
                result["altitude_m"] = gga["altitude_m"]
        return result
