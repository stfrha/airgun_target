"""
agt_raw.py - PC side of the airgun target raw-capture firmware.

Talks to the FPGA over the USB serial port, arms the capture, receives each
frame (4 channels x 4096 records) and saves it as CSV (+ PNG plot if
matplotlib is installed).

Examples:
    python agt_raw.py --port COM5 --info                 # check the link
    python agt_raw.py --port COM5 -n 10 -p shot          # 10 triggered captures
    python agt_raw.py --port COM5 --force -p noise       # one capture right now
    python agt_raw.py --port COM5 --baud 1000000 -n 5    # faster link
    python agt_raw.py --port COM5 --threshold 30 --pre 1024 -n 5

Options --threshold is in ADC codes (it is multiplied by DECIM for the FPGA).

CSV columns: time_us (0 = trigger record), ch0..ch3 in ADC codes (average of
DECIM samples, so fractional), channel order:
    ch0 = upper right (mv45)   ch1 = lower right (mv135)
    ch2 = lower left (mv225)   ch3 = upper left (mv315)

Needs: pip install pyserial   (numpy and matplotlib optional, for the plot)
"""
import argparse
import struct
import sys
import time

import serial

CLK_HZ = 40_000_000
RESET_BAUD = 115200
DECIM_DEFAULT = 8
CH_NAMES = ["UR", "LR", "LL", "UL"]


class Target:
    def __init__(self, port, baud=RESET_BAUD):
        self.ser = serial.Serial(port, baud, timeout=1.0)
        time.sleep(0.1)
        self.ser.reset_input_buffer()

    def cmd(self, payload, reply_len, expect=None):
        self.ser.reset_input_buffer()
        self.ser.write(bytes(payload))
        r = self.ser.read(reply_len)
        if len(r) != reply_len:
            raise IOError(f"no/short reply to {bytes(payload)!r}: {r!r}")
        if expect is not None and r != expect:
            raise IOError(f"unexpected reply to {bytes(payload)!r}: {r!r} (expected {expect!r})")
        return r

    def identify(self):
        return self.cmd(b"I", 4, b"AGT1")

    def status(self):
        r = self.cmd(b"S", 2)
        s = r[1]
        return {"armed": bool(s & 1), "triggered": bool(s & 2), "done": bool(s & 4)}

    def set_threshold(self, raw):
        raw = max(0, min(65535, int(raw)))
        self.cmd(b"T" + struct.pack(">H", raw), 1, b"t")

    def set_pre(self, pre):
        self.cmd(b"P" + struct.pack(">H", int(pre)), 1, b"p")

    def set_vid_bite(self, bits):
        self.cmd(b"V" + bytes([bits & 0x0F]), 1, b"v")

    def set_baud(self, baud):
        div = round(CLK_HZ / baud)
        actual = CLK_HZ / div
        if abs(actual - baud) / baud > 0.02:
            raise ValueError(f"{baud} baud: nearest is {actual:.0f} (div {div}), error too large")
        self.cmd(b"B" + struct.pack(">H", div), 1, b"b")
        time.sleep(0.05)                       # the FPGA switches after sending 'b'
        self.ser.baudrate = baud
        time.sleep(0.05)
        self.ser.reset_input_buffer()
        self.identify()                        # check the new rate works

    def arm(self):
        self.cmd(b"A", 1, b"a")

    def force(self):
        self.cmd(b"F", 1, b"f")

    def read_frame(self, timeout=None):
        """Wait for a frame. timeout None = wait forever (Ctrl+C to stop)."""
        t0 = time.time()
        sync = b""
        while True:
            c = self.ser.read(1)
            if c:
                sync = (sync + c)[-3:]
                if sync == b"\xA5\x5AD":
                    break
            if timeout is not None and time.time() - t0 > timeout:
                return None
        hdr = self._read_exact(11)
        n, pre, mask, decim, adc_div, ttime = struct.unpack(">HHBBBI", hdr)
        data = self._read_exact(n * 8)
        csum_rx = struct.unpack(">H", self._read_exact(2))[0]
        csum = sum(data) & 0xFFFF
        if csum != csum_rx:
            raise IOError(f"frame checksum error: received {csum_rx:#06x}, computed {csum:#06x}")
        recs = struct.unpack(">" + "H" * (n * 4), data)
        chans = [recs[c::4] for c in range(4)]
        return {"n": n, "pre": pre, "mask": mask, "decim": decim, "adc_div": adc_div,
                "time": ttime, "raw": chans}

    def _read_exact(self, n):
        buf = bytearray()
        deadline = time.time() + 5.0 + n * 10 / self.ser.baudrate * 2
        while len(buf) < n:
            chunk = self.ser.read(n - len(buf))
            buf += chunk
            if time.time() > deadline:
                raise IOError(f"frame truncated: got {len(buf)} of {n} bytes")
        return bytes(buf)


def save_frame(fr, base, plot=True):
    dt_us = fr["decim"] * fr["adc_div"] / CLK_HZ * 1e6
    d = fr["decim"]
    with open(base + ".csv", "w") as f:
        f.write("time_us,ch0_UR,ch1_LR,ch2_LL,ch3_UL\n")
        for i in range(fr["n"]):
            t = (i - fr["pre"]) * dt_us
            f.write(f"{t:.3f}," + ",".join(f"{fr['raw'][c][i] / d:.3f}" for c in range(4)) + "\n")
    if not plot:
        return
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    t = [(i - fr["pre"]) * dt_us for i in range(fr["n"])]
    fig, ax = plt.subplots(figsize=(12, 6))
    for c in range(4):
        ax.plot(t, [v / d for v in fr["raw"][c]], lw=0.8,
                label=f"ch{c} {CH_NAMES[c]}" + (" (trig)" if fr["mask"] >> c & 1 else ""))
    ax.axvline(0, color="k", lw=0.5)
    ax.set_xlabel("time from trigger [µs]")
    ax.set_ylabel("ADC code")
    ax.grid(True)
    ax.legend()
    ax.set_title(base)
    fig.tight_layout()
    try:
        fig.savefig(base + ".png", dpi=90)
    except OSError as e:                       # e.g. the PNG is open in a viewer (Windows)
        print(f"   warning: could not write {base}.png ({e}); CSV is saved")
    finally:
        plt.close(fig)


def next_index(prefix, start):
    """First capture number >= start whose CSV doesn't exist yet (never overwrite)."""
    import os
    k = start
    while os.path.exists(f"{prefix}_{k:03d}.csv"):
        k += 1
    return k


def main():
    ap = argparse.ArgumentParser(description="Airgun target raw capture")
    ap.add_argument("--port", required=True, help="serial port, e.g. COM5")
    ap.add_argument("--baud", type=int, default=None,
                    help="switch to this baud rate after connecting (e.g. 1000000)")
    ap.add_argument("--info", action="store_true", help="identify, show status and exit")
    ap.add_argument("-n", "--count", type=int, default=1, help="number of captures")
    ap.add_argument("-p", "--prefix", default="raw", help="file name prefix")
    ap.add_argument("--force", action="store_true", help="capture immediately (no trigger)")
    ap.add_argument("--threshold", type=float, default=None, help="trigger threshold in ADC codes")
    ap.add_argument("--pre", type=int, default=None, help="pre-trigger records (default 1024)")
    ap.add_argument("--decim", type=int, default=DECIM_DEFAULT,
                    help="DECIM of the firmware, used to scale --threshold (default 8)")
    ap.add_argument("--no-plot", action="store_true", help="CSV only")
    args = ap.parse_args()

    tgt = Target(args.port)
    tgt.identify()
    print("Connected: AGT1 firmware on", args.port)

    if args.baud:
        tgt.set_baud(args.baud)
        print("Link now at", args.baud, "baud")

    if args.threshold is not None:
        tgt.set_threshold(args.threshold * args.decim)
    if args.pre is not None:
        tgt.set_pre(args.pre)

    if args.info:
        print("Status:", tgt.status())
        return

    k = 0
    for n in range(1, args.count + 1):
        k = next_index(args.prefix, k + 1)
        if args.force:
            tgt.force()
            print(f"[{n}/{args.count}] forced capture ...")
        else:
            tgt.arm()
            print(f"[{n}/{args.count}] armed, waiting for a trigger ... (Ctrl+C to stop)")
        fr = tgt.read_frame()
        base = f"{args.prefix}_{k:03d}"
        save_frame(fr, base, plot=not args.no_plot)
        trig = ",".join(CH_NAMES[c] for c in range(4) if fr["mask"] >> c & 1) or "forced"
        d = fr["decim"]
        print(f"   saved {base}.csv  trigger: {trig}  "
              + "  ".join(f"{CH_NAMES[c]} {min(fr['raw'][c]) / d:.0f}..{max(fr['raw'][c]) / d:.0f}"
                          for c in range(4)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
        sys.exit(1)
