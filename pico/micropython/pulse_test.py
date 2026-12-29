# AGT Acquisition Board rev2 - bring-up steps A7 and A8 (test pulses)
# MicroPython on a Raspberry Pi Pico 2. No microphones connected.
# Switch the 9 V on before you start. Everything is switched off at the end.
#
# One channel at a time gets a 1.5 ms pulse at its microphone input.
# Only that channel may answer, and the answer must follow the pulse size.

import array
import machine
import rp2
import time
from machine import PWM, Pin

machine.freq(150_000_000)

SCLK, CS, SDOA, SDI, TEST_A, LEVEL = 2, 3, 4, 8, 12, 22
HIGH, LOW = rp2.PIO.OUT_HIGH, rp2.PIO.OUT_LOW
LEFT, RIGHT = rp2.PIO.SHIFT_LEFT, rp2.PIO.SHIFT_RIGHT

PICO_3V3 = 3.26             # measured at pin 36 on Alpha
LEVELS = (0.5, 1.0, 2.0)    # test level in volts
CODES_PER_VOLT = 11500      # calculated from the schematic values
FRAMES = 600                # about 6.5 us each


# One ADC register command, slow (3 MHz). Side-set: bit 0 SCLK, bit 1 CS.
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


# Reads all four channels over and over. Waits when nobody collects the data.
@rp2.asm_pio(sideset_init=(LOW, HIGH), in_shiftdir=LEFT,
             autopush=True, push_thresh=32)
def read_loop():
    wrap_target()
    nop().side(0b10)[7]
    set(x, 15).side(0b00)[7]
    label("bit")
    in_(pins, 4).side(0b00)
    nop().side(0b01)[1]
    jmp(x_dec, "bit").side(0b00)[1]
    wrap()


# One pulse on TEST_A-D. Takes: delay, channel pattern, width (1 MHz ticks).
@rp2.asm_pio(out_init=(LOW, LOW, LOW, LOW), out_shiftdir=RIGHT)
def pulse_once():
    wrap_target()
    pull(block)
    mov(x, osr)
    pull(block)
    label("wait")
    jmp(x_dec, "wait")
    out(pins, 4)
    pull(block)
    mov(x, osr)
    label("width")
    jmp(x_dec, "width")
    mov(pins, null)
    wrap()


def frame(sm, word):
    sm.put(word, 16)
    return sm.get() & 0xFFFF


def decode(buf):
    """Two words per frame -> four lists of signed values, channels A to D."""
    channels = ([], [], [], [])
    for n in range(0, len(buf), 2):
        a = b = c = d = 0
        for word in (buf[n], buf[n + 1]):
            for shift in range(28, -1, -4):
                nibble = word >> shift
                a = (a << 1) | (nibble & 1)
                b = (b << 1) | ((nibble >> 1) & 1)
                c = (c << 1) | ((nibble >> 2) & 1)
                d = (d << 1) | ((nibble >> 3) & 1)
        for values, v in zip(channels, (a, b, c, d)):
            values.append(v - 65536 if v & 0x8000 else v)
    return channels


def capture(pulse, reader, pattern):
    """Fire one pulse. Returns (front edge, back edge) for each channel."""
    buf = array.array("I", bytes(FRAMES * 8))
    pulse.put(1000)
    pulse.put(pattern)
    pulse.put(1500)
    reader.get(buf)
    result = []
    for values in decode(buf):
        rest = sum(values[10:90]) / 80
        edges = []
        for part in (values[90:270], values[270:]):
            lo, hi = min(part) - rest, max(part) - rest
            edges.append(lo if -lo >= hi else hi)
        result.append(edges)
    return result


def set_level(pwm, volts):
    pwm.duty_u16(int(volts / PICO_3V3 * 65535))
    time.sleep_ms(400)


pwr_en = Pin(9, Pin.OUT, value=0)
ref_en = Pin(10, Pin.OUT, value=0)
Pin(SCLK, Pin.OUT, value=0)
Pin(CS, Pin.OUT, value=1)
Pin(SDI, Pin.OUT, value=0)
for pin in range(SDOA, SDOA + 4):
    Pin(pin, Pin.IN)
for pin in range(TEST_A, TEST_A + 4):
    Pin(pin, Pin.OUT, value=0)
level_pwm = PWM(Pin(LEVEL), freq=100_000, duty_u16=0)

rp2.PIO(0).remove_program()
rp2.PIO(1).remove_program()
sms = []

try:
    print("Switching on A3.3V, then VREF")
    pwr_en.value(1)
    time.sleep_ms(5)
    ref_en.value(1)
    time.sleep(2)

    cmd = rp2.StateMachine(0, cmd_slow, freq=15_000_000, sideset_base=Pin(SCLK),
                           out_base=Pin(SDI), in_base=Pin(SDOA))
    sms.append(cmd)
    cmd.active(1)
    frame(cmd, 0xA0FF)                  # hard reset
    time.sleep_ms(10)
    frame(cmd, 0x9000)                  # normal mode
    frame(cmd, 0xA200)                  # one data line per channel
    frame(cmd, 0x2000)
    if frame(cmd, 0x0000) & 0x300 != 0x200:
        raise RuntimeError("The ADC does not answer. Run alpha_adc_test.py")
    cmd.active(0)

    reader = rp2.StateMachine(1, read_loop, freq=15_000_000,
                              sideset_base=Pin(SCLK), in_base=Pin(SDOA))
    pulse = rp2.StateMachine(4, pulse_once, freq=1_000_000,
                             out_base=Pin(TEST_A))
    sms += [reader, pulse]
    reader.active(1)
    pulse.active(1)

    gains = [[], [], [], []]
    worst = 0
    for volts in LEVELS:
        set_level(level_pwm, volts)
        print("\nTest level {:.1f} V, expect about {:d} codes".format(
            volts, int(CODES_PER_VOLT * volts)))
        print("  pulse on       A        B        C        D    back edge")
        for ch in range(4):
            result = capture(pulse, reader, 1 << ch)
            # Front edge down is expected, because the preamp inverts
            front = [edges[0] for edges in result]
            print("     {}    {}   {:+8.0f}".format(
                "ABCD"[ch], " ".join("{:+8.0f}".format(v) for v in front),
                result[ch][1]))
            gains[ch].append(front[ch] / volts)
            for other in range(4):
                if other != ch and front[ch]:
                    worst = max(worst, abs(front[other] / front[ch]))

    print("\nCodes per volt of test level (calculated: -{})".format(CODES_PER_VOLT))
    size_ok = linear_ok = True
    for ch in range(4):
        g = gains[ch]
        print("     {}    {}".format(
            "ABCD"[ch], " ".join("{:+8.0f}".format(v) for v in g)))
        for v in g:
            size_ok = size_ok and 0.75 < -v / CODES_PER_VOLT < 1.25
        linear_ok = linear_ok and max(g) - min(g) < 0.05 * abs(sum(g) / len(g))
    means = [sum(g) / len(g) for g in gains]
    match = (max(means) - min(means)) / abs(sum(means) / 4 or 1)

    print()
    for name, ok, note in (
            ("Size and direction", size_ok, "within 25 % of calculated"),
            ("Linear", linear_ok, "within 5 % over the three levels"),
            ("Channels alike", match < 0.10, "spread {:.1f} %".format(match * 100)),
            ("Only one answers", worst < 0.02,
             "worst other channel {:.2f} %".format(worst * 100))):
        print("{:20s} {}   {}".format(name, "PASS" if ok else "FAIL", note))
finally:
    for sm in sms:
        sm.active(0)
    for pin in range(TEST_A, TEST_A + 4):
        Pin(pin, Pin.OUT, value=0)
    level_pwm.duty_u16(0)
    ref_en.value(0)
    time.sleep_ms(100)
    pwr_en.value(0)
    print("VREF and A3.3V are OFF")
