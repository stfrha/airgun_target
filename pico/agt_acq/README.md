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
| Lower left | J1 | A | ch2 |
| Upper left | J2 | B | ch3 |
| Upper right | J3 | C | ch0 |
| Lower right | J4 | D | ch1 |

This is the cable order in the printed box, from firmware 0.2 on. Firmware 0.1 had J1 = lower
right, J2 = lower left, J4 = upper left. `info` shows the order (`mics`, J1 to J4).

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
| `R` b (1) | `r` | 1 = arm again by itself after every record |
| `D` | `d` | disarm, and `R` off |
| `K` seed (2) | 32768 bytes | test pattern, SPI only |

## Link to the Raspberry Pi

The same commands and records go over SPI0 (mode 3, the Pi is the controller). A record goes to
the side that armed. USB keeps working beside it. `pi/agt_link.py` is the Pi's end.

| Link header P1 | Signal | Pi GPIO | Pi header pin |
|---|---|---|---|
| 6 | SCLK | 11 | 23 |
| 8 | MOSI | 10 | 19 |
| 9 | MISO | 9 | 21 |
| 11 | CE0 | 8 | 24 |
| 12 | DATA_RDY | 25 | 22 |
| 14 | RUN | 24 | 18 |
| 7, 10 | GND | | 25, 20 |
| 4 | +5 V for the Pico | | 2 |

**P1 pins 1 and 2 carry about 9 V** when the board is powered. They must not touch the Pi.

Packet, both ways: `A6 5C`, length (2), payload, CRC-32 (4, as `zlib.crc32`, over length and
payload), big-endian. Commands go one per packet. DATA_RDY is high while a packet waits to be
read. Bytes outside packets are ignored.

On the Pi, once: `sudo raspi-config nonint do_spi 0` and
`sudo apt install python3-spidev python3-lgpio python3-serial python3-numpy git`. Then:

```
python3 pc/agt_acq_test.py --port spi info
python3 pc/agt_acq_test.py --port spi link
python3 pc/agt_acq_test.py --port spi rapid
python3 pc/agt_acq_test.py --port spi reset
python3 pc/agt_acq_test.py --port spi grid
```

## Build

With the Raspberry Pi Pico extension in VS Code: import this folder, SDK 2.2.0, board Pico 2.
Or: `cmake -S . -B build && cmake --build build` with `PICO_SDK_PATH` set.

`test/pio_sim.py build/agt_acq.pio.h` checks the PIO timing against a model of the ADC.
`test/fake_board.c` (Linux) runs the real trigger and command code on a pseudo terminal.
