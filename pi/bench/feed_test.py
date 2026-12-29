#!/usr/bin/env python3
"""Bench test for the paper-feed motor: Raspberry Pi -> TMC2209 -> MOONS' 42PM100 (100 steps/rev).

Same pins as on the control board: STEP GPIO13, DIR GPIO5, EN GPIO6 (high = motor off).
Needs only lgpio (sudo apt install python3-lgpio).

  python3 feed_test.py hold --seconds 10        motor on, standing still: set the current
  python3 feed_test.py turn --steps 100         one turn (full steps), --reverse for the other way
  python3 feed_test.py turn --mm 100            as much paper, by the roller's calculated size
  python3 feed_test.py turn --steps 2000 --speed 200 --accel 2000
  python3 feed_test.py sweep                    faster and faster, one turn each way: find where it stalls

The driver is on only while the program moves or holds the motor. Ctrl-C switches it off at once.
Add --dry-run to see the numbers without touching the pins.
"""
import argparse, math, sys, time

STEP, DIR, EN = 13, 5, 6
FULL_STEPS = 100                # per turn
MICRO = 8                       # MS1 and MS2 open
ROLLER_D = 21.5                 # mm over the O-rings, calculated: replace by a measured value
MM_PER_REV = math.pi * ROLLER_D
SETTLE = 0.05                   # s with the current on before the first step, and after the last
MAX_SPEED = 600                 # full steps/s, a typing-error guard


def ramp(pulses, speed, accel, start=40.0):
    """Delay in us after each of `pulses` microsteps: up to `speed`, level, down again.
    speed in full steps/s, accel in full steps/s2."""
    v0, v, a = min(start, speed) * MICRO, speed * MICRO, accel * MICRO
    out = []
    for i in range(pulses):
        n = min(i, pulses - 1 - i)                      # microsteps from the nearest end
        out.append(max(4, round(1e6 / min(v, math.sqrt(v0 * v0 + 2 * a * n)))))
    return out


class Feed:
    def __init__(self, chip=0):
        import lgpio
        self.lg = lgpio
        self.h = lgpio.gpiochip_open(chip)
        lgpio.gpio_claim_output(self.h, EN, 1)          # off before anything else
        lgpio.gpio_claim_output(self.h, DIR, 0)
        lgpio.gpio_claim_output(self.h, STEP, 0)

    def on(self):
        self.lg.gpio_write(self.h, EN, 0)
        time.sleep(SETTLE)

    def off(self):
        self.lg.gpio_write(self.h, EN, 1)

    def move(self, pulses, speed, accel, reverse=False):
        """The motor must be on. Returns when the last step has been made."""
        lg = self.lg
        lg.gpio_write(self.h, DIR, 1 if reverse else 0)
        time.sleep(0.001)
        wave = []
        for d in ramp(pulses, speed, accel):
            hi = d // 2
            wave += [lg.pulse(1, 1, hi), lg.pulse(0, 1, d - hi)]
        for i in range(0, len(wave), 1000):             # queue it in parts
            while lg.tx_room(self.h, STEP, lg.TX_WAVE) < 1:
                time.sleep(0.005)
            lg.tx_wave(self.h, STEP, wave[i:i + 1000])
        while lg.tx_busy(self.h, STEP, lg.TX_WAVE):
            time.sleep(0.005)
        time.sleep(SETTLE)

    def close(self):
        self.off()
        self.lg.gpiochip_close(self.h)


def describe(pulses, speed, accel):
    d = ramp(pulses, speed, accel)
    steps = pulses / MICRO
    print("%d microsteps = %.2f full steps = %.3f turns = %.1f mm of paper (calculated)"
          % (pulses, steps, steps / FULL_STEPS, steps / FULL_STEPS * MM_PER_REV))
    print("top speed %.0f full steps/s = %.0f mm/s, takes %.2f s"
          % (1e6 / min(d) / MICRO, 1e6 / min(d) / MICRO / FULL_STEPS * MM_PER_REV, sum(d) / 1e6))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    h = s.add_parser("hold", help="motor on, standing still")
    h.add_argument("--seconds", type=float, default=10)
    t = s.add_parser("turn", help="a number of steps or mm")
    g = t.add_mutually_exclusive_group()
    g.add_argument("--steps", type=float, help="full steps, %d per turn" % FULL_STEPS)
    g.add_argument("--mm", type=float)
    t.add_argument("--speed", type=float, default=100, help="full steps/s (default 100)")
    t.add_argument("--reverse", action="store_true")
    t.add_argument("--repeat", type=int, default=1)
    w = s.add_parser("sweep", help="one turn each way at higher and higher speed")
    w.add_argument("--to", type=float, default=400, help="last speed, full steps/s")
    for x in (t, w):
        x.add_argument("--accel", type=float, default=1000, help="full steps/s2 (default 1000)")
    for x in (h, t, w):
        x.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)

    top = {"hold": 1, "turn": getattr(a, "speed", 1), "sweep": getattr(a, "to", 1)}[a.cmd]
    if not 0 < top <= MAX_SPEED or getattr(a, "accel", 1) <= 0 or getattr(a, "repeat", 1) < 1:
        p.error("speed must be 1-%d full steps/s, accel and repeat above 0" % MAX_SPEED)
    if a.cmd == "turn":
        steps = a.mm / MM_PER_REV * FULL_STEPS if a.mm is not None else a.steps if a.steps is not None else FULL_STEPS
        pulses = round(steps * MICRO)
        if pulses < 1:
            p.error("the length must be above 0; use --reverse for the other way")
        describe(pulses, a.speed, a.accel)
    if a.dry_run:
        return

    f = Feed()
    try:
        f.on()
        if a.cmd == "hold":
            print("Motor on for %g s. Ctrl-C stops." % a.seconds)
            time.sleep(a.seconds)
        elif a.cmd == "turn":
            for i in range(a.repeat):
                f.move(pulses, a.speed, a.accel, a.reverse)
        else:
            v = 50
            while v <= a.to:
                print("%3d full steps/s = %3.0f mm/s" % (v, v / FULL_STEPS * MM_PER_REV), flush=True)
                for back in (False, True):
                    f.move(FULL_STEPS * MICRO, v, a.accel, back)
                    time.sleep(0.3)
                v += 50
            print("The mark on the shaft should be back where it started. If not, steps were lost.")
    except KeyboardInterrupt:
        print("\nStopped")
    finally:
        f.close()
        print("Motor off")


if __name__ == "__main__":
    main()