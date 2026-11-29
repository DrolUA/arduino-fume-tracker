"""Set UTC time through USB serial (pip install pyserial). Opening Uno may reset it."""
import argparse
import time
import serial

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('port', help='For example COM3 or /dev/ttyACM0')
args = parser.parse_args()
with serial.Serial(args.port, 115200, timeout=1) as port:
    time.sleep(3)  # Uno commonly resets when serial is opened.
    port.reset_input_buffer()
    port.write(f'TIME {int(time.time())}\n'.encode('ascii'))
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        line = port.readline().decode('ascii', errors='replace').strip()
        if line:
            print(line)
        if ',TIME_SYNC,' in line:
            break
    else:
        raise SystemExit('No TIME_SYNC acknowledgment; check board and port.')

