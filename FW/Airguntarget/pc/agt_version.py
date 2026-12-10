#!/usr/bin/env python3
"""
agt_version.py - talk to the old airgun_target FPGA firmware over its serial port.

Protocol (from FW/airgun_package.vhd, serial_cmd.vhd, transmit_sequencer.vhd):
  * UART 9600 baud, 8 data bits, no parity, 1 stop bit (40 MHz / (4*9600) / 4).
  * PC -> FPGA: one command byte. Upper nibble 0x1 = "send version"
    (lower nibble is latched as cmd_parameter but unused). Other bytes are ignored.
  * FPGA -> PC: framed messages, byte 0 = message id, byte 1 = total length.
      id 1, len 11: version, bytes 2..10 ASCII, e.g. "FW: 02.03"
      id 0, len 14: shot, four 24-bit little-endian times: LL, LR, UL, UR
    Shot messages are sent whenever the firmware detects a shot, so they can
    show up while waiting for the version reply.

Usage:
  python agt_version.py --list
  python agt_version.py COM5
  python agt_version.py COM5 --listen        # then keep printing shot messages
Needs pyserial:  pip install pyserial
"""

import argparse
import sys
import time

import serial
import serial.tools.list_ports

BAUD = 9600
CMD_VERSION = 0x10

MSG_SHOT, MSG_VER = 0, 1
MSG_LEN = {MSG_SHOT: 14, MSG_VER: 11}


class FrameReader:
    """Pulls framed messages out of the byte stream, resyncing on garbage."""

    def __init__(self, ser, verbose=False):
        self.ser = ser
        self.buf = bytearray()
        self.verbose = verbose

    def read_msg(self, timeout):
        end = time.monotonic() + timeout
        while True:
            msg = self._extract()
            if msg is not None:
                return msg
            if time.monotonic() >= end:
                return None
            data = self.ser.read(self.ser.in_waiting or 1)
            if data and self.verbose:
                print("  rx:", data.hex(" "))
            self.buf += data

    def _extract(self):
        while len(self.buf) >= 2:
            mid, mlen = self.buf[0], self.buf[1]
            if mid in MSG_LEN and mlen == MSG_LEN[mid]:
                if len(self.buf) < mlen:
                    return None          # wait for the rest
                msg = bytes(self.buf[:mlen])
                del self.buf[:mlen]
                return msg
            if self.verbose:
                print(f"  skipping stray byte 0x{self.buf[0]:02x}")
            del self.buf[0]
        return None


def u24(b, i):
    return b[i] | (b[i + 1] << 8) | (b[i + 2] << 16)


def describe(msg):
    if msg[0] == MSG_VER:
        return "VERSION: " + msg[2:].decode("ascii", errors="replace")
    t = [u24(msg, i) for i in (2, 5, 8, 11)]
    return "SHOT: LL={} LR={} UL={} UR={}  (raw counts)".format(*t)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port", nargs="?", help="serial port, e.g. COM5 or /dev/ttyUSB0")
    ap.add_argument("--list", action="store_true", help="list serial ports and exit")
    ap.add_argument("--baud", type=int, default=BAUD)
    ap.add_argument("--retries", type=int, default=3)
    ap.add_argument("--timeout", type=float, default=1.0, help="seconds per attempt")
    ap.add_argument("--listen", action="store_true",
                    help="after the version, keep printing incoming messages (Ctrl-C to stop)")
    ap.add_argument("-v", "--verbose", action="store_true", help="hex-dump raw bytes")
    args = ap.parse_args()

    if args.list or not args.port:
        for p in serial.tools.list_ports.comports():
            print(f"{p.device:12s} {p.description}  [{p.hwid}]")
        if not args.port:
            print("\nGive a port name, e.g.: python agt_version.py COM5")
        return 0

    with serial.Serial(args.port, args.baud, bytesize=8, parity="N",
                       stopbits=1, timeout=0.05) as ser:
        ser.reset_input_buffer()
        rd = FrameReader(ser, args.verbose)
        got_version = False

        for attempt in range(1, args.retries + 1):
            if args.verbose:
                print(f"attempt {attempt}: tx: {CMD_VERSION:02x}")
            ser.write(bytes([CMD_VERSION]))
            end = time.monotonic() + args.timeout
            while time.monotonic() < end:
                msg = rd.read_msg(end - time.monotonic())
                if msg is None:
                    break
                print(describe(msg))
                if msg[0] == MSG_VER:
                    got_version = True
                    break
            if got_version:
                break
            print(f"no version reply (attempt {attempt}/{args.retries})")

        if not got_version:
            print("No answer. Check port, baud rate, TX/RX wiring, and that reset_n is released.")
            if not args.listen:
                return 1

        if args.listen:
            print("Listening for messages, Ctrl-C to stop ...")
            try:
                while True:
                    msg = rd.read_msg(1.0)
                    if msg:
                        print(time.strftime("%H:%M:%S"), describe(msg))
            except KeyboardInterrupt:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

