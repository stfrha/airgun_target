# AGT Acquisition Board rev2 - bring-up step A4 (talk to the AD7380-4)
# MicroPython on a Raspberry Pi Pico 2. Switch the 9 V on before you start.
# Prints PASS or FAIL. Everything is switched off again when the script ends.

import machine
import rp2
import time
from machine import Pin

machine.freq(150_000_000)

SCLK, CS, SDOA, SDI = 2, 3, 4, 8
HIGH, LOW = rp2.PIO.OUT_HIGH, rp2.PIO.OUT_LOW
LEFT = rp2.PIO.SHIFT_LEFT

# Side-set: bit 0 = SCLK, bit 1 = CS. The ADC changes SDO when SCLK rises.


# Slow: reads SDO just before SCLK rises.
@rp2.asm_pio(sideset_init=(LOW, HIGH), out_init=LOW,
             out_shiftdir=LEFT, in_shiftdir=LEFT)
def cmd_slow():
    wrap_target()
    pull(block).side(0b10)
    set(x, 15).side(0b00)[7]
    label("bit")
    in_(pins, 1).side(0b00)
    out(pins, 1).side(0b01)[1]
    jmp(x_dec, "bit").side(0b00)[1]
    push(block).side(0b10)[7]
    wrap()


# Full speed only: the 2-cycle input delay makes "in" see SDO as it was
# when SCLK rose. Same bit timing as the planned streaming program.
@rp2.asm_pio(sideset_init=(LOW, HIGH), out_init=LOW,
             out_shiftdir=LEFT, in_shiftdir=LEFT)
def cmd_fast():
    wrap_target()
    pull(block).side(0b10)
    set(x, 15).side(0b00)[7]
    label("bit")
    out(pins, 1).side(0b01)[1]
    in_(pins, 1).side(0b00)
    jmp(x_dec, "bit").side(0b00)[1]
    push(block).side(0b10)[7]
    wrap()


# Slow: reads all four SDO lines at once. SDI stays low (no command).
@rp2.asm_pio(sideset_init=(LOW, HIGH), in_shiftdir=LEFT,
             autopush=True, push_thresh=32)
def read_four():
    wrap_target()
    pull(block).side(0b10)
    set(x, 15).side(0b00)[7]
    label("bit")
    in_(pins, 4).side(0b00)
    nop().side(0b01)[1]
    jmp(x_dec, "bit").side(0b00)[1]
    nop().side(0b10)[7]
    wrap()


def make_cmd(sm_id, program, freq):
    return rp2.StateMachine(sm_id, program, freq=freq, sideset_base=Pin(SCLK),
                            out_base=Pin(SDI), in_base=Pin(SDOA))


def frame(sm, word):
    sm.put(word, 16)
    return sm.get() & 0xFFFF


def read_reg(sm, addr):
    frame(sm, addr << 12)
    return frame(sm, 0x0000)


def pattern_test(sm, count):
    """Write test patterns to the alert-low register and read them back."""
    errors = 0
    value = 0xA5A
    for n in range(count):
        frame(sm, 0xC000 | value)
        got = read_reg(sm, 4)
        if got & 0xFFF != value:
            errors += 1
            if errors <= 5:
                print("   wrote 0x{:03X}, read 0x{:04X}".format(value, got))
        elif n == 0:
            print("   wrote 0x{:03X}, read 0x{:04X}".format(value, got))
        value = 0x5A5 if n == 0 else (value * 1229 + 577) & 0xFFF
    frame(sm, 0xC800)
    print("   {} of {} wrong".format(errors, count))
    return errors == 0


def read_channels(sm):
    """One frame: four signed 16-bit values, channels A to D."""
    sm.put(0)
    bits = (sm.get() << 32) | sm.get()
    values = [0, 0, 0, 0]
    for i in range(15, -1, -1):
        nibble = (bits >> (4 * i)) & 0xF
        for ch in range(4):
            values[ch] = (values[ch] << 1) | ((nibble >> ch) & 1)
    return [v - 65536 if v & 0x8000 else v for v in values]


pwr_en = Pin(9, Pin.OUT, value=0)
ref_en = Pin(10, Pin.OUT, value=0)
Pin(SCLK, Pin.OUT, value=0)
Pin(CS, Pin.OUT, value=1)
Pin(SDI, Pin.OUT, value=0)
for pin in range(SDOA, SDOA + 4):
    Pin(pin, Pin.IN)

rp2.PIO(0).remove_program()
results = []
sms = []

try:
    print("Switching on A3.3V, then VREF")
    pwr_en.value(1)
    time.sleep_ms(5)
    ref_en.value(1)
    time.sleep(1)

    slow = make_cmd(0, cmd_slow, 15_000_000)
    sms.append(slow)
    slow.active(1)
    frame(slow, 0xA0FF)                 # hard reset
    time.sleep_ms(10)
    status = read_reg(slow, 3)
    ok = status & 0x100 == 0
    results.append(("ADC start-up", ok))
    print("1. Alert register 0x{:04X}".format(status))

    frame(slow, 0x9000)                 # normal mode
    frame(slow, 0xA200)                 # one data line per channel
    config2 = read_reg(slow, 2)
    results.append(("4-wire mode", config2 & 0x300 == 0x200))
    print("2. Configuration 2 0x{:04X}, expect 2 as the third digit from the right"
          .format(config2))

    print("3. Pattern test, SCLK 3 MHz")
    results.append(("Patterns at 3 MHz", pattern_test(slow, 1000)))
    slow.active(0)

    print("4. Pattern test, SCLK 30 MHz")
    fast = make_cmd(1, cmd_fast, 150_000_000)
    sms.append(fast)
    fast.active(1)
    results.append(("Patterns at 30 MHz", pattern_test(fast, 1000)))
    frame(fast, 0x0000)                 # leave SDI low
    fast.active(0)

    print("5. All four channels, 500 samples")
    four = rp2.StateMachine(2, read_four, freq=15_000_000,
                            sideset_base=Pin(SCLK), in_base=Pin(SDOA))
    sms.append(four)
    four.active(1)
    read_channels(four)                 # first result is old
    samples = [read_channels(four) for _ in range(500)]
    four.active(0)
    for ch in range(4):
        data = [s[ch] for s in samples]
        mean = sum(data) / len(data)
        print("   {}: mean {:8.1f}  min {:6d}  max {:6d}   ({:.2f} mV)".format(
            "ABCD"[ch], mean, min(data), max(data), mean * 3300 / 32768))

    print()
    for name, ok in results:
        print("{:20s} {}".format(name, "PASS" if ok else "FAIL"))
    input("Measure A3.3V if you like, then press Enter to switch off ")
finally:
    for sm in sms:
        sm.active(0)
    ref_en.value(0)
    time.sleep_ms(100)
    pwr_en.value(0)
    print("VREF and A3.3V are OFF")
