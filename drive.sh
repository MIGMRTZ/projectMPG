#!/usr/bin/env bash
# Linux hardware launcher. Device setup is explicit; this script never chmods devices.
set -u
usage() {
  echo "Usage: drive.sh --adapter XX:XX:XX:XX:XX:XX [--python PATH] [--output NEW.json]"
  echo "Pre-bind /dev/rfcomm0 to the adapter and grant only the intended user access."
}
die() { echo "drive.sh: $*" >&2; exit 1; }
adapter=""
python="${PYTHON:-python3}"
output=""
while (($#)); do
  case "$1" in
    --adapter|--python|--output)
      (($# >= 2)) || die "missing value for $1"
      case "$1" in
        --adapter) adapter="$2" ;;
        --python) python="$2" ;;
        --output) output="$2" ;;
      esac
      shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; die "unknown argument: $1" ;;
  esac
done
[[ "$adapter" =~ ^([[:xdigit:]]{2}:){5}[[:xdigit:]]{2}$ ]] || die "provide a valid --adapter Bluetooth address"
[[ "$OSTYPE" == linux* ]] || die "hardware launcher requires Linux and BlueZ rfcomm"
command -v rfcomm >/dev/null 2>&1 || die "rfcomm not found; install BlueZ tools"
command -v "$python" >/dev/null 2>&1 || die "Python interpreter not found: $python"
"$python" -c 'import sys; assert sys.version_info >= (3, 8); import obd, serial' >/dev/null 2>&1 || die "Python 3.8+ with python-OBD and pyserial is required; see README.md"
# Confirm the existing binding matches the configured adapter; no implicit sudo.
binding=$(rfcomm show 0 2>/dev/null) || die "rfcomm0 is not bound; see README.md"
[[ "${binding,,}" == *"${adapter,,}"* ]] || die "rfcomm0 is not bound to $adapter"
for device in /dev/rfcomm0 /dev/ttyACM0; do
  [[ -c "$device" ]] || die "$device is missing or not a character device"
  [[ -r "$device" && -w "$device" ]] || die "$device is not readable/writable by this user; configure a restricted device group"
done
[[ -z "$output" || ! -e "$output" ]] || die "output already exists: $output"
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || die "cannot locate script directory"
args=()
[[ -z "$output" ]] || args=(--output "$output")
exec "$python" "$script_dir/log_drive.py" "${args[@]}"
