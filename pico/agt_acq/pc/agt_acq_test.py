"""
agt_acq_test.py - bench tests for the AGT Acquisition Board firmware (agt_acq).

    python agt_acq_test.py --port COM7 info            # state of the board
    python agt_acq_test.py --port COM7 noise           # rest level and noise, no microphones
    python agt_acq_test.py --port COM7 shot 3.0 -2.0   # a virtual shot, solved like a real one
    python agt_acq_test.py --port COM7 grid            # 7 x 7 virtual shots over the target

On the Raspberry Pi, over SPI instead of USB:

    python3 agt_acq_test.py --port spi link            # which SPI speeds work
    python3 agt_acq_test.py --port spi rapid           # auto-rearm: no shot lost or doubled
    python3 agt_acq_test.py --port spi grid            # and all the others above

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
        sys.path[:0] = [str(up / "python"), str(up / "FW" / "agt_raw" / "pc"), str(up / "pi")]
        break
else:
    sys.exit("Put this file inside the airgun_target repo: it needs python/agt_solve.py "
             "and FW/agt_raw/pc/agt_raw.py")
import agt_raw
import agt_solve

CYCLES_PER_US = 150
OFF = 0xFFFFFFFF
SOLVE_TH = 500                    # edge threshold for the solver, 16-bit codes


class Extras:
    adc_to_frame = None               # record channel of ADC A, B, C, D (J1..J4)

    def info(self):
        line = self.text(b"Q").decode("ascii", "replace")
        if "fw=" not in line:
            raise IOError(f"no answer to Q: {line!r}")
        info = dict(item.split("=", 1) for item in line.split())
        mics = info.get("mics", "LR,LL,UR,UL")          # firmware 0.1 does not say
        self.adc_to_frame = [agt_raw.CH_NAMES.index(m) for m in mics.split(",")]
        return info

    def level(self, volts):
        self.cmd(b"L" + struct.pack(">H", round(volts * 1000)), 1, b"l")
        time.sleep(0.4)

    def pulse(self, delays_us, width_us=1000):
        """Delays in us in frame order (UR, LR, LL, UL). None = no pulse."""
        words = [OFF if delays_us[f] is None else round(delays_us[f] * CYCLES_PER_US)
                 for f in self.adc_to_frame]
        self.cmd(b"X" + struct.pack(">H4I", width_us, *words), 1, b"x")


class UsbBoard(Extras, agt_raw.Target):
    def text(self, command):
        self.ser.reset_input_buffer()
        self.ser.write(command)
        return self.ser.readline()


def spi_board(hz, pins=None):
    import agt_link

    class SpiBoard(Extras, agt_link.SpiBoard):
        def text(self, command):
            return self.message(command)
    return SpiBoard(hz, pins)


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
    print("  mic (plug)    mean    RMS    min    max   largest step   bits that never move")
    for adc, ch in enumerate(board.adc_to_frame):
        x = v[:, ch].astype(int)
        steps = max(np.abs(np.diff(r[:, ch])).max() for r in all_v)
        low = [b for b in range(3) if len(set((x >> b) & 1)) == 1]
        rms = x.std()
        ok = ok and not low and rms < 50 and abs(x.mean()) < 1000
        print(f"  {agt_raw.CH_NAMES[ch]} (J{adc + 1})  {x.mean():8.1f} {rms:6.2f} {x.min():6d} "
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


def cmd_link(board, a):
    print(f"{a.packets} packets of 32 kB at each speed")
    best = 0
    for mhz in (1, 2, 4, 6, 8, 10, 12):
        board.pins.speed(mhz * 1e6)
        t0 = time.monotonic()
        good = sum(board.pattern(k) for k in range(a.packets))
        rate = good * 32768 / (time.monotonic() - t0) / 1000
        print(f"  {mhz:3d} MHz: {a.packets - good} bad, {rate:5.0f} kB/s", flush=True)
        if good < a.packets:
            break
        best = mhz
    board.pins.speed(a.mhz * 1e6)
    ok = best >= 2 * a.mhz
    print(f"PASS: no errors up to {best} MHz, twice the normal {a.mhz:g} MHz" if ok else
          f"FAIL: no errors up to {best} MHz, wanted twice the normal {a.mhz:g} MHz")
    return ok


def cmd_reset(board, a):
    board.set_threshold(777)
    board.pins.reset()
    time.sleep(4)
    info = board.info()
    ok = info["threshold"] == "500" and not check(info)     # 500 = the start value
    print("PASS: the Pi can restart the Pico" if ok else f"FAIL: no restart, or not running after it: {info}")
    return ok


def cmd_rapid(board, a):
    board.set_threshold(1000)
    board.level(1.0)
    board.set_rearm(True)
    board.arm()
    time.sleep(0.05)
    seen, late = [], []
    for k in range(a.shots):
        board.pulse([3.0 * c for c in range(4)], 200)
        t0 = time.monotonic()
        f = board.read_frame(1)
        late.append(1000 * (time.monotonic() - t0))
        seen.append(f and f["time"])
        time.sleep(0.05)
    board.disarm()
    extra = board.read_frame(0.2)
    board.set_rearm(False)
    board.pulse([0, 0, 0, 0], 200)
    ghost = board.read_frame(0.2)
    board.level(0)
    lost = seen.count(None)
    print(f"  {a.shots} pulses, {lost} lost, {extra is not None:d} too many, "
          f"{ghost is not None:d} while disarmed")
    print(f"  record on the Pi {np.mean(late):.0f} ms after the pulse (worst {max(late):.0f} ms)")
    ok = lost == 0 and extra is None and ghost is None and len(set(seen)) == a.shots
    print("PASS" if ok else "FAIL")
    return ok


def main():
    ap = argparse.ArgumentParser(description="Bench tests for the acquisition board")
    ap.add_argument("--port", required=True, help="serial port of the Pico, e.g. COM7, or spi on the Pi")
    ap.add_argument("--mhz", type=float, default=4, help="SPI speed (default 4 MHz)")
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
    p = sub.add_parser("link")
    p.add_argument("--packets", type=int, default=50)
    p.set_defaults(run=cmd_link)
    sub.add_parser("reset").set_defaults(run=cmd_reset)
    p = sub.add_parser("rapid")
    p.add_argument("--shots", type=int, default=50)
    p.set_defaults(run=cmd_rapid)
    a = ap.parse_args()
    if a.what in ("link", "rapid", "reset") and a.port != "spi":
        ap.error(f"{a.what} is only for --port spi")

    board = spi_board(a.mhz * 1e6) if a.port == "spi" else UsbBoard(a.port)
    board.identify()
    info = board.info()
    if a.what != "info" and check(info):
        sys.exit("FAIL: " + "; ".join(check(info)))
    sys.exit(0 if a.run(board, a) else 1)


if __name__ == "__main__":
    main()
