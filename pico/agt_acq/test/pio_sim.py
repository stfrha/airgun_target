"""Runs the assembled PIO code (build/agt_acq.pio.h) clock by clock against a model of
the AD7380-4 and checks data and timing.   python pio_sim.py build/agt_acq.pio.h"""
import random, re, sys

text = open(sys.argv[1]).read()
PROG = {m[1]: [int(h, 16) for h in re.findall(r"(0x[0-9a-f]{4}), //", m[2])]
        for m in re.finditer(r"(\w+)_program_instructions\[\] = \{(.*?)\};", text, re.S)}


class SM:
    def __init__(s, code, side_bits, in_pin=0, push=0, pull=0, right=False):
        s.code, s.sb, s.in_pin, s.push, s.pull, s.right = code, side_bits, in_pin, push, pull, right
        s.pc = s.x = s.y = s.isr = s.icnt = s.osr = s.delay = 0
        s.ocnt = 32
        s.tx, s.rx, s.side, s.out = [], [], None, None

    def step(s, pins):
        if s.delay:
            s.delay -= 1
            return
        w = s.code[s.pc]
        field = w >> 8 & 31
        if s.sb:
            s.side = field >> (5 - s.sb)
            field &= (1 << 5 - s.sb) - 1
        op, a, b = w >> 13, w >> 5 & 7, w & 31
        nxt = (s.pc + 1) % len(s.code)
        if op == 0:
            if a == 2:
                if s.x: nxt = b
                s.x = s.x - 1 & 0xFFFFFFFF
            elif a == 4:
                if s.y: nxt = b
                s.y = s.y - 1 & 0xFFFFFFFF
            else: assert a == 0, a
        elif op == 2:
            s.isr = (s.isr << b | pins >> s.in_pin & (1 << b) - 1) & 0xFFFFFFFF
            s.icnt += b
            if s.push and s.icnt >= s.push: s.rx.append(s.isr); s.isr = s.icnt = 0
        elif op == 3:
            if s.pull and s.ocnt >= s.pull:
                if not s.tx: return
                s.osr, s.ocnt = s.tx.pop(0), 0
            n = b or 32
            if s.right: v = s.osr & (1 << n) - 1; s.osr >>= n
            else: v = s.osr >> 32 - n; s.osr = s.osr << n & 0xFFFFFFFF
            s.ocnt += n
            if a == 0: s.out = v
            else: assert a == 1; s.x = v
        elif op == 4:
            if a & 4:
                if not s.tx: return
                s.osr = s.tx.pop(0)
            else: s.rx.append(s.isr); s.isr = s.icnt = 0
        elif op == 5: assert w & 0xFF == 0x42
        elif op == 7:
            if a == 1: s.x = b
            else: assert a == 2; s.y = b
        s.pc, s.delay = nxt, field


class ADC:
    """Clocks of 6.67 ns. delay = SCLK edge to a new SDO bit at the Pico pin."""
    def __init__(s, delay):
        s.delay, s.cs, s.ck, s.t, s.conv, s.sh = delay, 1, 0, 0, [0] * 4, [0] * 4
        s.hist, s.sent, s.falls, s.rises, s.cs_rise = [(-9, 0)], [], [], [], -99

    def step(s, cs, ck):
        new = False
        if s.cs and not cs:
            assert s.t - s.cs_rise >= 3, "CS high too short"
            s.falls.append(s.t); s.rises = []
            s.sh, s.conv = s.conv[:], [random.randrange(65536) for _ in range(4)]
            s.sent.append(s.conv); new = True
        if not cs and ck and not s.ck:
            if not s.rises: s.first = s.t - s.falls[-1]
            s.rises.append(s.t); s.sh = [v << 1 & 0xFFFF for v in s.sh]; new = True
        if cs and not s.cs: s.cs_rise = s.t; assert len(s.rises) == 16
        s.cs, s.ck = cs, ck
        if new: s.hist = s.hist[-4:] + [(s.t + s.delay, sum((s.sh[c] >> 15) << 4 + c for c in range(4)))]
        s.t += 1

    def pins(s, t):
        return [v for w, v in s.hist if w <= t][-1]


for delay in (0, 1, 2, 3, 4):
    adc, sms = ADC(delay), [SM(PROG["adc_stream"], 2, 4 + k, push=16) for k in range(4)]
    for t in range(120 * 400):
        pins = adc.pins(t - 2)                          # input synchroniser
        for m in sms: m.step(pins)
        assert len({m.side for m in sms}) == 1
        adc.step(sms[0].side >> 1, sms[0].side & 1)
    good = all(sms[c].rx[n] == adc.sent[n - 1][c] for c in range(4) for n in range(1, 398))
    periods = {b - a for a, b in zip(adc.falls, adc.falls[1:])}
    print(f"SDO delay {delay} clocks ({delay * 6.67:4.1f} ns): data {'right' if good else 'WRONG'}, "
          f"period {periods} clocks, first SCLK {adc.first * 6.67:.0f} ns after CS")
    assert good or delay == 0

# Test pulses: edges at 0, 100, 101, 5000 clocks, width 1000 -> words as pulse.c makes them
words = [1 | 97 << 4, 7 | (1000 - 100 - 3) << 4, 6 | 97 << 4, 0 | (5000 - 1100 - 3) << 4,
         8 | 997 << 4, 0]
m, log, last = SM(PROG["test_pulse"], 0, pull=32, right=True), [], 0
m.tx = words[:]
for t in range(9000):
    m.step(0)
    if m.out is not None and m.out != last: log.append((t, m.out)); last = m.out
t0 = log[0][0]
log = [(t - t0, p) for t, p in log]
print("pulse edges:", log)
assert log == [(0, 1), (100, 7), (1000, 6), (1100, 0), (5000, 8), (6000, 0)]
print("PASS")
