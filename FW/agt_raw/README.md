# Airgun target – raw-capture firmware (AGT1)

FPGA firmware for the four-ADC processing unit (XC2V2000-FF896-5) that captures the four microphone channels and sends the raw samples to the PC. No shot detection or position calculation in the FPGA; that is done in Python.

```
src/          VHDL (ISE 10.1, XST, VHDL-93)
constraints/  agt_raw_top.ucf – same pins as the old design (FW/Airguntarget)
sim/          tb_agt_raw_top.vhd – self-checking testbench for ISim
pc/           agt_raw.py – host program (pyserial; numpy/matplotlib for plots)
ise/          ISE 10.1 project (create it here, see below)
```

The old, known-good design stays in `FW/Airguntarget` (tag `old-fw-working`) as a reference.

## What it does

| Step | Detail |
|---|---|
| Clock | DH1 40 MHz → IBUFG → BUFG (no DCM), as in the working old build |
| Reset | FRESET_N (synchronised) + 256-cycle power-on reset |
| ADC clock | 40 MHz / 4 = **10 MS/s** on `CLK_0` / `CLK_1` (old firmware: 769 kHz) |
| Capture | ADC buses registered in the IOBs, value taken 75 ns after the ADC clock edge |
| Decimation | sum of 8 samples per channel → **1.25 MS/s** (0.8 µs per record); sum = 8 × ADC code |
| Trigger | any channel leaves its own running baseline (time constant ≈ 3.3 ms) by more than a threshold; or forced by the host |
| Buffer | 4096 records (3.3 ms), default 1024 before the trigger |
| Link | serial 8N1, **115200 baud at power-up**, switchable by command (e.g. 1 Mbaud) |
| LEDs | `LED_N(0)` on while armed, `LED_N(1)` on while finishing/sending a capture |

Ports, pin names and idle levels of all other devices on the board are identical to `AIRGUN_TARGET_TOP`.

Channel order: ch0 = MV45 (upper right), ch1 = MV135 (lower right), ch2 = MV225 (lower left), ch3 = MV315 (upper left).

## ISE 10.1 project

1. New project in `FW/agt_raw/ise`, top-level source type HDL. Device XC2V2000, package FF896, speed −5. Synthesis XST, simulator ISE Simulator, language VHDL.
2. Add the six files in `src/` and `constraints/agt_raw_top.ucf`. Top = `agt_raw_top`.
3. Add `sim/tb_agt_raw_top.vhd` with association *Behavioral Simulation*.
4. Map properties: *Pack I/O Registers/Latches into IOBs* = **For Inputs and Outputs** (or For Inputs Only).
5. Generate Programming File → Startup Options → *FPGA Start-Up Clock*: **JTAG Clock** while loading over JTAG, **CCLK** for the PROM (.mcs).
6. In git, keep `.ise`, `.ipf` (and optionally `.ut`, a known-good `.bit`/`.mcs`); ignore the rest (same `.gitignore` as the old project).

## Simulate first

Select `tb_agt_raw_top`, run *Simulate Behavioral Model*, then `run 5 ms` in the ISim console. It uses a 64-record buffer and a fast UART and checks: identify, configuration, a triggered capture (step on channel 2), a forced capture right after it (catches a duplicate frame), and a baud-rate change. It ends with `TEST PASSED`, or stops at the first failure.

## First run on the board

```
pip install pyserial numpy matplotlib
python pc/agt_raw.py --port COM5 --info               # "Connected: AGT1 ..." + status
python pc/agt_raw.py --port COM5 --force -p rest      # capture at rest
python pc/agt_raw.py --port COM5 -n 5 -p snap         # triggered captures
python pc/agt_raw.py --port COM5 --baud 1000000 -n 5  # faster link, if the line driver allows it
```

From the first `rest` capture, check:
- **Rest level** per channel (expected around mid-scale, ≈ 512, from the old ChipScope data ≈ 130/256).
- **Noise**: only the low bits should move. Noise in the high bits, or values jumping between ~0 and ~1023, means a reversed MV bus or two's-complement data (then set generic `ADC_TWOS_COMP => true`).
- All four channels alive and different from each other.

At 115200 baud a frame (32.8 kB) takes about 3 s; at 1 Mbaud about 0.35 s.

## Protocol

Host → FPGA, one command at a time, wait for the reply:

| Command | Reply | Meaning |
|---|---|---|
| `I` | `AGT1` | identify |
| `S` | `S`, status | bit0 armed, bit1 triggered, bit2 done |
| `A` | `a` | arm |
| `F` | `f` | force a capture (arms first if idle) |
| `T` hi lo | `t` | threshold, in sample units (= ADC codes × 8) |
| `P` hi lo | `p` | pre-trigger records (0..4095) |
| `V` b | `v` | `VID_BITE(3:0)` = test-video switches |
| `B` hi lo | `b` | UART divider (clocks per bit, ≥ 8); `b` comes at the old rate |

Don't change `P` while armed. The frame is sent automatically when a capture completes:
`A5 5A 'D'`, N (2), PRE (2), MASK (1), DECIM (1), ADC_DIV (1), TIME (4), N × 4 × 16-bit records, 16-bit byte sum. Big-endian.

## Default parameters (generics in `agt_raw_top`)

`ADC_DIV 4`, `DECIM 8`, `DEPTH_LOG2 12`, `BASE_SHIFT 12`, `UART_DIV_RESET 347` (115200), `THRESH_RESET 160` (20 codes), `PRE_RESET 1024`.

## Changes from the first version (agt_raw_capture.zip, 2026-11-30)

- Top level: ports renamed to match `AIRGUN_TARGET_TOP` exactly (uses the same UCF); DH1 → IBUFG → BUFG; idle levels copied from the working design (notably `BINEN_N = "11"`, plus `FBITETR`, `YID`, `YIRDY_N`, `EXTRA`; the unused `dbe_n`/`dpage_n`/`drdy_n` ports are gone).
- `agt_host_if`: fixed a duplicate frame. After the last byte it went straight to idle while the capture block was still DONE for one more cycle, so the same frame was sent twice and the next command was lost.
- `agt_capture`: the baseline starts at the first sample after reset (was 0, ≈ 10 ms to settle), and keeps following the input while a frame is being sent (was frozen ≈ 3 s, which could cause a false trigger on re-arm after slow drift).
