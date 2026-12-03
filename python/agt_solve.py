#!/usr/bin/env python3
"""
agt_solve.py - hit position from AGT1 raw captures (agt_raw.py CSV files).

Coordinates: cm, origin at the centre of the hole, x right, y up (seen from the
shooter). Mics at (+-7.1, +-7.1) cm, 1 cm behind the paper plane (2026-12-03).

Timing: each channel is high-passed (a centred 20 us moving average is
subtracted, removing the slow pressure swell that a bean pushes ahead of it),
then the first crossing of +-TH codes is taken, interpolated between records.
Solver: least squares for (x, y, t0) with
    arrival = t0 + sqrt((x-xm)^2 + (y-ym)^2 + z^2) / c,   c = 343 m/s.

Usage:
    python agt_solve.py test_002.csv                       # solve one capture
    python agt_solve.py test_002.csv --true 5.5 -0.4       # compare with the hole
    python agt_solve.py --list shots.txt                   # batch + offset calibration
        shots.txt: one line per shot:  <csv file> <x> <y>   (# = comment)
    python agt_solve.py test_010.csv --offset 0.06 -0.28   # apply a calibration offset (cm)

Reads both normal CSV and Swedish-Excel CSV (';' separators, ',' decimals).
Only needs numpy.
"""
import argparse
import sys
import numpy as np

NAMES = ["UR", "LR", "LL", "UL"]                      # CSV column order ch0..ch3
MIC = np.array([[7.1, 7.1], [7.1, -7.1], [-7.1, -7.1], [-7.1, 7.1]])  # cm
Z_MIC = 1.0                                           # cm behind the paper plane
C_SOUND = 343.0                                       # m/s
DT_US = 0.8                                           # record spacing (1.25 MS/s)


def load(fn):
    with open(fn, encoding="utf-8", errors="replace") as f:
        text = f.read()
    lines = [l for l in text.splitlines() if l.strip()]
    if ";" in lines[0]:
        lines = [l.replace(",", ".").replace(";", ",") for l in lines]
    d = np.array([[float(v) for v in l.split(",")] for l in lines[1:]])
    return d[:, 0], d[:, 1:5]


def highpass(x, n=25):
    return x - np.convolve(x, np.ones(n) / n, "same")


def arrival_times(t_us, raw, th=40.0, n=25):
    """Arrival time (us) per channel, or raises ValueError if a channel has no edge."""
    x = raw - np.median(raw[:200], axis=0)
    out = []
    for i in range(4):
        h = highpass(x[:, i], n)
        h[: n] = 0.0                                  # ignore filter edge effects
        h[-n:] = 0.0
        idx = np.where(np.abs(h) > th)[0]
        if len(idx) == 0:
            raise ValueError(f"no sharp edge on {NAMES[i]} (max {np.abs(h).max():.0f} codes "
                             f"after high-pass) - probably no puncture in this capture")
        j = idx[0]
        a, b = abs(h[j - 1]), abs(h[j])
        out.append(t_us[j - 1] + (th - a) / (b - a) * DT_US)
    return np.array(out)


def model(p, mic=MIC, z=Z_MIC, c=C_SOUND):
    """Travel time (us) from point p (cm) to each mic."""
    d = np.sqrt(((p[None, :] - mic) ** 2).sum(1) + z * z)
    return d / c * 1e4                                 # cm / (m/s) -> us


def solve(t, mic=MIC, z=Z_MIC, c=C_SOUND):
    """Gauss-Newton for (x, y, t0); several start points. Returns (xy, rms residual us)."""
    best = None
    for g in [(0, 0), (4, 4), (-4, 4), (4, -4), (-4, -4)]:
        v = np.array([g[0], g[1], t.min() - 100.0])
        for _ in range(50):
            p = v[:2]
            d = np.sqrt(((p[None, :] - mic) ** 2).sum(1) + z * z)
            r = t - (v[2] + d / c * 1e4)
            J = np.column_stack([(p[0] - mic[:, 0]) / d / c * 1e4,
                                 (p[1] - mic[:, 1]) / d / c * 1e4,
                                 np.ones(4)])
            step, *_ = np.linalg.lstsq(J, r, rcond=None)
            v = v + step
            if np.abs(step[:2]).max() < 1e-6:
                break
        p = v[:2]
        r = t - (v[2] + model(p, mic, z, c))
        rms = float(np.sqrt(np.mean(r ** 2)))
        if best is None or rms < best[1]:
            best = (p.copy(), rms)
    return best


def analyse(fn, th=40.0, offset=(0.0, 0.0)):
    t_us, raw = load(fn)
    t = arrival_times(t_us, raw, th)
    p, rms = solve(t)
    p = p - np.array(offset)
    return p, rms, t


def main():
    ap = argparse.ArgumentParser(description="Hit position from AGT1 raw captures")
    ap.add_argument("files", nargs="*", help="CSV files from agt_raw.py")
    ap.add_argument("--true", nargs=2, type=float, metavar=("X", "Y"), help="true hole position (cm)")
    ap.add_argument("--list", help="text file with lines: <csv> <x> <y>")
    ap.add_argument("--th", type=float, default=40.0, help="edge threshold in codes (default 40)")
    ap.add_argument("--offset", nargs=2, type=float, default=(0.0, 0.0), metavar=("DX", "DY"),
                    help="calibration offset in cm, subtracted from the solution")
    a = ap.parse_args()

    shots = [(f, tuple(a.true) if a.true else None) for f in a.files]
    if a.list:
        for line in open(a.list, encoding="utf-8"):
            line = line.split("#")[0].strip()
            if line:
                f, x, y = line.split()
                shots.append((f, (float(x.replace(",", ".")), float(y.replace(",", ".")))))
    if not shots:
        ap.print_help()
        return 1

    errs = []
    for fn, true in shots:
        try:
            p, rms, t = analyse(fn, a.th, a.offset)
        except ValueError as e:
            print(f"{fn}: {e}")
            continue
        rel = ", ".join(f"{NAMES[i]} {t[i] - t.min():5.1f}" for i in range(4))
        flag = "" if rms < 8 else "   <-- poor fit, check the capture"
        s = f"{fn}: ({p[0]:6.2f}, {p[1]:6.2f}) cm  resid {rms:4.1f} us  [{rel} us]{flag}"
        if true is not None:
            e = p - np.array(true)
            errs.append(e)
            s += f"\n    hole ({true[0]}, {true[1]})  error dx {10 * e[0]:+5.1f} dy {10 * e[1]:+5.1f} = {10 * np.hypot(*e):4.1f} mm"
        print(s)

    if len(errs) >= 2:
        E = np.array(errs)
        off = E.mean(0)
        print(f"\n{len(E)} shots: RMS error {10 * np.sqrt((E ** 2).sum(1).mean()):.1f} mm, "
              f"mean offset dx {10 * off[0]:+.1f} dy {10 * off[1]:+.1f} mm")
        if len(errs) >= 3:
            loo = [np.hypot(*(E[k] - np.delete(E, k, 0).mean(0))) for k in range(len(E))]
            print(f"offset-corrected (leave-one-out): mean {10 * np.mean(loo):.1f} mm, max {10 * np.max(loo):.1f} mm")
            print(f"-> calibration: --offset {off[0]:.3f} {off[1]:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
