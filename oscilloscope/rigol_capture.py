"""
rigol_capture.py - grab single-shot captures from a Rigol DS1000Z-series scope (DS1102Z-E)
over USB, saving the raw samples (CSV) and a screenshot (PNG) for each shot.

Usage examples:
    python rigol_capture.py --info                 # check the connection, show settings
    python rigol_capture.py --setup --info         # apply pulse-capture settings, then show them
    python rigol_capture.py --setup -n 10 -p pop   # apply settings, then capture 10 shots
    python rigol_capture.py --setup --trig-ch 2 --level 0.05 -n 5   # trigger on CH2 at 50 mV
    python rigol_capture.py --screenshot           # just save a screenshot of the screen now
    python rigol_capture.py -n 10 -p pop           # arm, wait for a trigger, save; 10 times
    python rigol_capture.py -n 1 -p test --no-png  # one capture, CSV only
    python rigol_capture.py --read-now -p sv4      # save what the stopped scope holds now (no new trigger)

Set up the scope by hand first (channels, V/div, time/div, trigger level, edge).
The script only arms SINGLE, waits for the trigger, and reads the data.

Existing files are never overwritten: numbering continues after the highest
existing <prefix>_NNN.csv.

Files: <prefix>_001.csv  (columns: time_s, CH1_V, CH2_V)
       <prefix>_001.png  (screenshot)

Needs: pip install pyvisa   +  NI-VISA (or Rigol UltraSigma, which installs it)
Mac:   brew install libusb; pip install pyvisa pyvisa-py pyusb   (pyvisa-py backend, '@py')
       pyvisa-py over USB needs small read requests; the script uses 256 B automatically.
"""
import argparse
import sys
import time
import warnings

import pyvisa

POINTS_PER_READ = 100000
IO_CHUNK = 1024 * 1024

# NI-VISA warns about a missing optional config file; harmless.
warnings.filterwarnings("ignore", category=pyvisa.errors.VisaIOWarning)


def find_scope(rm):
    for res in rm.list_resources():
        if "USB" in res:
            try:
                inst = rm.open_resource(res)
                inst.chunk_size = IO_CHUNK      # bytes per USB read request
                inst.timeout = 10000            # ms
                idn = inst.query("*IDN?").strip()
                if "RIGOL" in idn.upper():
                    return inst, idn
                inst.close()
            except pyvisa.VisaIOError:
                pass
    sys.exit("No Rigol scope found. Is NI-VISA installed and the USB cable connected?")


def recover(scope):
    """Get the USB-TMC link back in step after a failed read."""
    try:
        scope.clear()            # not supported by pyvisa-py over USB
    except Exception:
        pass
    time.sleep(0.5)
    try:                                 # drain anything left over from the broken transfer
        old = scope.timeout
        scope.timeout = 300
        while True:
            scope.read_raw()
    except Exception:
        pass
    finally:
        scope.timeout = old


def screenshot(scope, filename):
    data = scope.query_binary_values(":DISP:DATA? ON,OFF,PNG", datatype="B", container=bytes)
    with open(filename, "wb") as f:
        f.write(data)


def channel_on(scope, ch):
    return scope.query(f":CHAN{ch}:DISP?").strip() in ("1", "ON")


def read_channel(scope, ch):
    """Read the full acquisition memory of one channel (scope must be stopped)."""
    scope.write(f":WAV:SOUR CHAN{ch}")
    scope.write(":WAV:MODE RAW")
    scope.write(":WAV:FORM BYTE")
    pre = scope.query(":WAV:PRE?").split(",")
    points = int(pre[2])
    xinc, xorig = float(pre[4]), float(pre[5])
    yinc, yorig, yref = float(pre[7]), float(pre[8]), float(pre[9])

    raw = bytearray()
    chunk = POINTS_PER_READ              # points per :WAV:DATA? (max 250000 in BYTE mode)
    start = 1
    while start <= points:
        stop = min(start + chunk - 1, points)
        scope.write(f":WAV:STAR {start}")
        scope.write(f":WAV:STOP {stop}")
        try:
            block = scope.query_binary_values(":WAV:DATA?", datatype="B", container=bytes)
        except Exception as e:           # pyvisa-py USB-TMC can choke on large Rigol reads (macOS)
            if chunk <= 1000:
                raise
            chunk //= 2
            print(f"   read failed ({type(e).__name__}: {e}); clearing and retrying with {chunk} points per read")
            recover(scope)
            continue
        if len(block) != stop - start + 1:
            print(f"   warning: asked for {stop - start + 1} points, got {len(block)}")
        raw += block
        start = stop + 1

    volts = [(b - yorig - yref) * yinc for b in raw]
    return volts, xinc, xorig


def setup_pulse_capture(scope, trig_ch, level):
    """Settings for mic-pulse captures: 100 us/div, fixed memory depth, edge trigger."""
    scope.write(":RUN")                          # memory depth can only be set while running
    time.sleep(0.3)
    scope.write(":TIM:MAIN:SCAL 0.0001")         # 100 us/div -> 1.2 ms window
    scope.write(":TIM:MAIN:OFFS 0.0003")         # trigger 300 us left of centre: 300 us before, 900 us after
    two_ch = channel_on(scope, 1) and channel_on(scope, 2)
    scope.write(f":ACQ:MDEP {60000 if two_ch else 120000}")   # -> 50 / 100 MSa/s
    scope.write(":TRIG:MODE EDGE")
    scope.write(f":TRIG:EDGE:SOUR CHAN{trig_ch}")
    scope.write(":TRIG:EDGE:SLOP POS")
    scope.write(f":TRIG:EDGE:LEV {level}")
    time.sleep(0.3)
    print("Set up: 100 us/div, memory depth", scope.query(":ACQ:MDEP?").strip(),
          ", sample rate", scope.query(":ACQ:SRAT?").strip(), "Sa/s,",
          f"trigger CH{trig_ch} rising at {level} V")


def wait_for_trigger(scope, poll=0.1):
    scope.write(":SING")
    time.sleep(0.5)                      # give the scope time to arm
    while True:
        status = scope.query(":TRIG:STAT?").strip()
        if status == "STOP":
            return
        time.sleep(poll)


def next_index(prefix, start):
    import os
    k = start
    while os.path.exists(f"{prefix}_{k:03d}.csv"):
        k += 1
    return k


def save_csv(filename, channels, data, xinc, xorig):
    n = min(len(data[ch]) for ch in channels)
    with open(filename, "w") as f:
        f.write("time_s," + ",".join(f"CH{ch}_V" for ch in channels) + "\n")
        for i in range(n):
            t = xorig + i * xinc
            f.write(f"{t:.9e}," + ",".join(f"{data[ch][i]:.5f}" for ch in channels) + "\n")
    return n


def main():
    ap = argparse.ArgumentParser(description="Single-shot capture from a Rigol DS1000Z scope")
    ap.add_argument("-n", "--count", type=int, default=1, help="number of shots to capture")
    ap.add_argument("-p", "--prefix", default="shot", help="file name prefix")
    ap.add_argument("--no-png", action="store_true", help="skip the screenshot per shot")
    ap.add_argument("--screenshot", action="store_true", help="only save a screenshot now and exit")
    ap.add_argument("--info", action="store_true", help="show connection and settings and exit")
    ap.add_argument("--setup", action="store_true",
                    help="apply pulse-capture settings (100 us/div, fixed memory depth, edge trigger) first")
    ap.add_argument("--trig-ch", type=int, default=1, help="trigger channel for --setup (default 1)")
    ap.add_argument("--level", type=float, default=0.1, help="trigger level in volts for --setup (default 0.1)")
    ap.add_argument("--read-now", action="store_true",
                    help="don't arm: read the acquisition the (stopped) scope holds now, once")
    ap.add_argument("--backend", default="",
                    help="pyvisa backend: '' = NI-VISA if installed, else pyvisa-py; '@py' = pyvisa-py (Mac)")
    ap.add_argument("--points-per-read", type=int, default=100000,
                    help="points per :WAV:DATA? read (default 100000; halves itself on a failed read)")
    ap.add_argument("--io-chunk", type=int, default=0,
                    help="bytes per VISA read request (default: 256 with pyvisa-py, 1 MiB with NI-VISA)")
    args = ap.parse_args()

    global POINTS_PER_READ, IO_CHUNK
    rm = pyvisa.ResourceManager(args.backend)
    backend = rm.visalib.__class__.__module__.split(".")[0]
    POINTS_PER_READ = args.points_per_read
    if args.io_chunk:
        IO_CHUNK = args.io_chunk
    elif backend == "pyvisa_py":
        IO_CHUNK = 256          # pyvisa-py USB-TMC on macOS: requests > ~500 B fail on the DS1102Z-E (2026-12-12)
    else:
        IO_CHUNK = 1024 * 1024  # NI-VISA: whole block in one transfer
    scope, idn = find_scope(rm)
    print(f"VISA backend: {backend}, io_chunk {IO_CHUNK} B")
    print("Connected:", idn)

    if args.setup:
        setup_pulse_capture(scope, args.trig_ch, args.level)

    if args.info:
        print("Sample rate :", scope.query(":ACQ:SRAT?").strip(), "Sa/s")
        print("Memory depth:", scope.query(":ACQ:MDEP?").strip())
        print("Time/div    :", scope.query(":TIM:MAIN:SCAL?").strip(), "s")
        for ch in (1, 2):
            if channel_on(scope, ch):
                print(f"CH{ch} V/div  :", scope.query(f":CHAN{ch}:SCAL?").strip(), "V")
        return

    if args.screenshot:
        name = f"{args.prefix}_screen.png"
        screenshot(scope, name)
        print("Saved", name)
        return

    channels = [ch for ch in (1, 2) if channel_on(scope, ch)]
    if not channels:
        sys.exit("No channel is switched on.")
    print("Channels:", ", ".join(f"CH{c}" for c in channels))

    if args.read_now:
        status = scope.query(":TRIG:STAT?").strip()
        if status != "STOP":
            sys.exit(f"Scope is not stopped (trigger status {status}). Press STOP or use a SINGLE capture first; "
                     "the waveform on screen is only kept while the scope is stopped.")
        args.count = 1

    k = 0
    for n_shot in range(1, args.count + 1):
        k = next_index(args.prefix, k + 1)
        if args.read_now:
            print("Reading the stopped acquisition ...")
        else:
            print(f"[{n_shot}/{args.count}] armed, waiting for trigger ... (Ctrl+C to stop)")
            wait_for_trigger(scope)
        data, xinc, xorig = {}, None, None
        for ch in channels:
            data[ch], xinc, xorig = read_channel(scope, ch)
        base = f"{args.prefix}_{k:03d}"
        n = save_csv(base + ".csv", channels, data, xinc, xorig)
        print(f"   saved {base}.csv ({n} points, {1 / xinc / 1e6:.1f} MSa/s)")
        if not args.no_png:
            screenshot(scope, base + ".png")
            print(f"   saved {base}.png")

    if not args.read_now:
        scope.write(":RUN")              # with --read-now the scope stays stopped, screen unchanged
    print("Done.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
