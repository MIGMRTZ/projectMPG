"""Print fresh GPS fixes using the same validated reader as the logger."""
import time
from sensor_collection import GPSReader

def main():
    import serial
    reader = GPSReader(serial.Serial)
    reader.start()
    try:
        while reader.thread.is_alive():
            fix = reader.snapshot()
            if fix:
                print(fix)
            else:
                print("no fresh GPS fix yet")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nGPS test ended")
    finally:
        reader.stop()

if __name__ == "__main__":
    main()
