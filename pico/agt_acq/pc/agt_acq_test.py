"""
agt_acq_test.py - bench tests for the AGT Acquisition Board firmware (agt_acq).

    python agt_acq_test.py --port COM7 info            # state of the board
    python agt_acq_test.py --port COM7 noise           # rest level and noise, no microphones
    python agt_acq_test.py --port COM7 shot 3.0 -2.0   # a virtual shot, solved like a real one
    python agt_acq_test.py --port COM7 grid            # 7 x 7 virtual shots over the target

A virtual shot is four test pulses with the delays that sound from (x, y) would
have (cm from the window centre, seen from the shooter). It goes through the
preamps, the ADC, the trigger and the solver. No microphones connected.

Uses agt_raw.py and agt_solve.py from the repo. Needs pyserial and numpy.
"""
import argparse
import math
import pathlib
import struct
import sys
import tempfile
import time

import numpy as np

here = pathlib.Path(__file__).resolve()
for up in here.parents:
    if (up / "python" / "agt_solve.py").exists():
        sys.path[:0] = [str(up / "python"), str(up / "FW" / "agt_raw" / "pc")]
        break
else:
    sys.exit("Put this file inside the airgun_target repo: it needs python/agt_solve.py "
             "and FW/agt_raw/pc/agt_raw.py")
import agt_raw
import agt_solve

CYCLES_PER_US = 150
OFF = 0xFFFFFFFF
ADC_TO_FRAME = [1, 2, 0, 3]       # ADC A, B, C, D (J1..J4) = LR, LL, UR, UL
SOLVE_TH = 500                    # edge threshold for the solver, 16-bit codes


class Board(agt_raw.Target):
    def info(self):
        self.ser.reset_input_buffer()
        self.ser.write(b"Q")
        line = self.ser.readline().decode("ascii", "replace")
        if "fw=" not in line:
            raise IOError(f"no answer to Q: {line!r}")
        return dict(item.split("=", 1) for item in line.split())

    def level(self, volts):
        self.cmd(b"L" + struct.pack(">H", round(volts * 1000)), 1, b"l")
        time.sleep(0.4)

    def pulse(self, delays_us, width_us=1000):
        """Delays in us in frame order (UR, LR, LL, UL). None = no pulse."""
        words = [OFF if delays_us[f] is None else round(delays_us[f] * CYCLES_PER_US)
                 for f in ADC_TO_FRAME]
        self.cmd(b"X" + struct.pack(">H4I", width_us, *words), 1, b"x")


def values(frame):
    """N x 4 array in codes, 0 = 0 V."""
    return np.array(frame["raw"], float).T - 32768


def check(info):
    problems = []
    if info["adc"] != "running":
        problems.append({"no_9V": "the board has no 9 V supply",
                         "fault": "the ADC does not answer correctly"}[info["adc"]])
    else:
        if abs(int(info["rate"]) - 1250000) > 2500:
            problems.append("wrong sample rate")
        if int(info["fifo_overflow"]) or int(info["overrun"]):
            problems.append("samples were lost")
        if int(info["spread"]) > 4:
            problems.append("the four channels are out of step")
        if int(info["backlog_max"]) > 8000:
            problems.append("the trigger loop is too slow")
    return problems


def cmd_info(board, a):
    info = board.info()
    for key, value in info.items():
        print(f"  {key:14s} {value}")
    problems = check(info)
    print("PASS" if not problems else "FAIL: " + "; ".join(problems))
    return not problems


def cmd_noise(board, a):
    print(f"{a.records} records of 3.3 ms at 1.25 MS/s, in 16-bit codes (1 code = 0.1 mV)")
    all_v = []
    for _ in range(a.records):
        board.force()
        all_v.append(values(board.read_frame(5)))
    v = np.vstack(all_v)
    ok = True
    print("  mic (ADC)     mean    RMS    min    max   largest step   bits that never move")
    for adc, ch in enumerate(ADC_TO_FRAME):
        x = v[:, ch].astype(int)
        steps = max(np.abs(np.diff(r[:, ch])).max() for r in all_v)
        low = [b for b in range(3) if len(set((x >> b) & 1)) == 1]
        rms = x.std()
        ok = ok and not low and rms < 50 and abs(x.mean()) < 1000
        print(f"  {agt_raw.CH_NAMES[ch]} ({'ABCD'[adc]})   {x.mean():8.1f} {rms:6.2f} {x.min():6d} "
              f"{x.max():6d}   {steps:12.0f}   {low or 'none'}")
    print("PASS" if ok else "FAIL: expected a mean within 1000, RMS below 50, and moving low bits")
    return ok


def virtual_shot(board, x, y, plot_base=None):
    travel = agt_solve.model(np.array([x, y]))          # us to each mic
    board.arm()
    time.sleep(0.02)
    board.pulse(travel - travel.min())
    frame = board.read_frame(3)
    if frame is None:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        base = plot_base or str(pathlib.Path(tmp) / "shot")
        agt_raw.save_frame(frame, base, plot=bool(plot_base))
        try:
            p, rms, t = agt_solve.analyse(base + ".csv", SOLVE_TH)
        except ValueError as e:
            print("  ", e)
            return None
    skew = (t - t.min()) - (travel - travel.min())      # us, all errors of the electronics
    return p, rms, skew - skew.mean(), np.abs(values(frame)).max()


def cmd_shot(board, a):
    board.set_threshold(a.threshold)
    board.level(a.level)
    r = virtual_shot(board, a.x, a.y, a.save)
    board.level(0)
    if r is None:
        print("FAIL: no record, or no edge in it")
        return False
    p, rms, skew, peak = r
    err = 10 * math.hypot(p[0] - a.x, p[1] - a.y)
    print(f"  sent ({a.x:.2f}, {a.y:.2f}) cm, solved ({p[0]:.3f}, {p[1]:.3f}) cm: error {err:.3f} mm")
    print(f"  residual {rms:.3f} us, largest value {peak:.0f} codes")
    print("PASS" if err < 0.5 else "FAIL: more than 0.5 mm")
    return err < 0.5


def cmd_grid(board, a):
    board.set_threshold(a.threshold)
    board.level(a.level)
    errors, skews = [], []
    print("Error in mm. Rows from y = +6 to -6 cm, columns from x = -6 to +6 cm")
    for y in (6, 4, 2, 0, -2, -4, -6):
        row = []
        for x in (-6, -4, -2, 0, 2, 4, 6):
            r = virtual_shot(board, x, y)
            if r is None:
                row.append("  ----")
                errors.append(99.0)
                continue
            errors.append(10 * math.hypot(r[0][0] - x, r[0][1] - y))
            skews.append(r[2])
            row.append(f"{errors[-1]:6.3f}")
        print("  " + " ".join(row), flush=True)
    board.level(0)
    if skews:
        print("Mean timing error per channel: " + ", ".join(
            f"{agt_raw.CH_NAMES[c]} {1000 * v:+.0f} ns" for c, v in enumerate(np.mean(skews, 0))))
    print(f"49 shots: mean {np.mean(errors):.3f} mm, largest {max(errors):.3f} mm")
    print("PASS" if max(errors) < 0.5 else "FAIL: more than 0.5 mm")
    return max(errors) < 0.5


def main():
    ap = argparse.ArgumentParser(description="Bench tests for the acquisition board")
    ap.add_argument("--port", required=True, help="serial port of the Pico, e.g. COM7")
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("info").set_defaults(run=cmd_info)
    p = sub.add_parser("noise")
    p.add_argument("--records", type=int, default=10)
    p.set_defaults(run=cmd_noise)
    for name, run in (("shot", cmd_shot), ("grid", cmd_grid)):
        p = sub.add_parser(name)
        if name == "shot":
            p.add_argument("x", type=float)
            p.add_argument("y", type=float)
            p.add_argument("--save", metavar="NAME", help="keep NAME.csv and NAME.png")
        p.add_argument("--level", type=float, default=1.0, help="pulse size in volts, 0..2")
        p.add_argument("--threshold", type=int, default=1000, help="trigger, 16-bit codes")
        p.set_defaults(run=run)
    a = ap.parse_args()

    board = Board(a.port)
    board.identify()
    info = board.info()
    if a.what != "info" and check(info):
        sys.exit("FAIL: " + "; ".join(check(info)))
    sys.exit(0 if a.run(board, a) else 1)


if __name__ == "__main__":
    main()
