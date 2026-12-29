# AGT Acquisition Board firmware (agt_acq)

Firmware for the Raspberry Pi Pico 2 on the acquisition board rev2. It samples all four
microphone channels at 1.25 MS/s, finds the trigger and sends raw records over USB in the
same AGT1 format as the FPGA firmware (`FW/agt_raw/README.md`). All analysis is on the PC or Pi.

```
agt_acq.uf2   ready-built firmware
src/          C code (Pico SDK 2.2.0) and PIO programs
pc/           agt_acq_test.py: noise and virtual-shot tests
test/         tests that run on a PC without a board
```

## Install

Hold BOOTSEL while plugging in the USB, then copy `agt_acq.uf2` to the drive RP2350. It replaces
MicroPython (copy the MicroPython .uf2 back to use the scripts in `pico/` again). The Pico gets a
new COM port.

The LED (LED1) is steady while the ADC samples, and blinks slowly if there is no 9 V or the ADC
does not answer. The board starts and stops the ADC by itself when the 9 V comes and goes.

## Use

```
pip install pyserial numpy matplotlib
python pc/agt_acq_test.py --port COM7 info
python pc/agt_acq_test.py --port COM7 noise
python pc/agt_acq_test.py --port COM7 shot 3.0 -2.0 --save virtual
python pc/agt_acq_test.py --port COM7 grid
python ../../FW/agt_raw/pc/agt_raw.py --port COM7 --decim 1 --threshold 1000 -n 5 -p snap
python ../../python/agt_solve.py snap_001.csv --th 500
```

`agt_raw.py` works unchanged, but **always give `--decim 1`** with `--threshold`: the values are
16-bit codes here, not 10-bit. `agt_solve.py` needs `--th 500` or so instead of 40.

| Microphone | Connector | ADC channel | Record channel |
|---|---|---|---|
| Lower right | J1 | A | ch1 |
| Lower left | J2 | B | ch2 |
| Upper right | J3 | C | ch0 |
| Upper left | J4 | D | ch3 |

## Differences from the FPGA firmware

- Values are 16-bit, 32768 = 0 V, 1 code = 0.1 mV at the ADC. DECIM = 1 and ADC_DIV = 32, which
  gives `agt_raw.py` the right 0.8 us.
- Default threshold 500 codes, pre-trigger 1024 records.
- `B` and `V` are accepted and do nothing. `A` and `F` answer `?` while the ADC is not running.
- The part before the trigger is always there, also right after arming.

Extra commands (numbers big-endian):

| Command | Reply | Meaning |
|---|---|---|
| `Q` | one line of text | state: supply, sample rate, errors, spare time in the trigger loop |
| `L` mV (2) | `l` | test-pulse level, 0..3000 mV. Wait 0.4 s afterwards |
| `X` width us (2), 4 x delay (4 each) | `x` | test pulses on ADC A..D. Delay in clocks of 1/150 us, FFFFFFFF = none |

## Build

With the Raspberry Pi Pico extension in VS Code: import this folder, SDK 2.2.0, board Pico 2.
Or: `cmake -S . -B build && cmake --build build` with `PICO_SDK_PATH` set.

`test/pio_sim.py build/agt_acq.pio.h` checks the PIO timing against a model of the ADC.
`test/fake_board.c` (Linux) runs the real trigger and command code on a pseudo terminal.
