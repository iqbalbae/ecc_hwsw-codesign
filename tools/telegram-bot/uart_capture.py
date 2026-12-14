#!/usr/bin/env python3
"""Print what the board sends on its USB-UART for N seconds (115200 8N1).

    uart_capture.py [seconds]          # default 30, max 999
Port: $ECC_UART_DEV (default /dev/ttyUSB1, the Zybo's UART channel; ttyUSB0 is JTAG).
Standard library only. The user running the bot must be in the 'dialout' group.
"""
import os
import select
import sys
import termios
import time
import tty


def main():
    secs = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    dev = os.environ.get("ECC_UART_DEV", "/dev/ttyUSB1")
    fd = os.open(dev, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        tty.setraw(fd)
        attrs = termios.tcgetattr(fd)
        attrs[4] = attrs[5] = termios.B115200
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        print(f"--- {dev} @115200 for {secs}s ---", flush=True)
        end = time.time() + secs
        while (left := end - time.time()) > 0:
            r, _, _ = select.select([fd], [], [], min(left, 1.0))
            if r:
                data = os.read(fd, 4096)
                sys.stdout.write(data.decode(errors="replace").replace("\r", ""))
                sys.stdout.flush()
    finally:
        os.close(fd)
    print("\n--- end ---")


if __name__ == "__main__":
    main()
