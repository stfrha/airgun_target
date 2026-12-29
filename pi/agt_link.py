"""
agt_link.py - the acquisition board on the Raspberry Pi's SPI bus.

SpiBoard has the same methods as agt_raw.Target (USB), plus auto-rearm and disarm.
Pins, as on the control board: SPI0 with CE0 (GPIO 8-11), DATA_RDY GPIO25, RUN GPIO24.

Packet, both ways: A6 5C, length (2, big-endian), payload, CRC-32 (4) over length and
payload. Bytes between packets are ignored. See pico/agt_acq/README.md.

Needs: sudo apt install python3-spidev python3-lgpio python3-serial python3-numpy
"""
import pathlib
import struct
import sys
import time
import zlib

for up in pathlib.Path(__file__).resolve().parents:
    if (up / "FW" / "agt_raw" / "pc" / "agt_raw.py").exists():
        sys.path.insert(0, str(up / "FW" / "agt_raw" / "pc"))
        break
import agt_raw

DATA_RDY, RUN = 25, 24
MAX_PAYLOAD = 32784
CHUNK = 4096                                  # spidev's largest transfer
RECORD = b"\xA5\x5AD"


class Pins:
    """The real SPI bus and DATA_RDY."""
    def __init__(self, hz):
        import lgpio
        import spidev
        self.lg = lgpio
        self.chip = lgpio.gpiochip_open(0)
        lgpio.gpio_claim_input(self.chip, DATA_RDY, lgpio.SET_PULL_DOWN)
        self.spi = spidev.SpiDev()
        self.spi.open(0, 0)
        self.spi.mode = 3
        self.speed(hz)

    def speed(self, hz):
        self.spi.max_speed_hz = int(hz)

    def transfer(self, data):
        return bytes(self.spi.xfer3(list(data)))

    def ready(self):
        return self.lg.gpio_read(self.chip, DATA_RDY) == 1

    def reset(self):
        """Restarts the Pico: RUN low, then released (the Pico has the pull-up)."""
        self.lg.gpio_claim_output(self.chip, RUN, 0)
        time.sleep(0.05)
        self.lg.gpio_claim_input(self.chip, RUN)

    def close(self):
        self.spi.close()
        self.lg.gpiochip_close(self.chip)


class SpiBoard(agt_raw.Target):
    def __init__(self, hz=4_000_000, pins=None):
        self.pins = pins or Pins(hz)
        self.buf = bytearray()
        self.replies, self.records = [], []
        self.bad = 0                          # packets with a wrong checksum
        deadline = time.time() + 1            # empty what an earlier program left behind
        while self.pins.ready() and time.time() < deadline:
            self.pins.transfer(bytes(CHUNK))

    # ---- packets

    def _need(self):
        """Sorts finished packets out of the buffer. Returns the bytes missing in the next one."""
        b = self.buf
        while True:
            k = b.find(b"\xA6")
            if k < 0:
                b.clear()
                return 4
            del b[:k]
            if len(b) < 4:
                if len(b) > 1 and b[1] != 0x5C:
                    del b[:1]
                    continue
                return 4 - len(b)
            n = b[2] << 8 | b[3]
            if b[1] != 0x5C or not 0 < n <= MAX_PAYLOAD:
                del b[:1]
                continue
            if len(b) < n + 8:
                return n + 8 - len(b)
            if zlib.crc32(b[2:4 + n]) != int.from_bytes(b[4 + n:8 + n], "big"):
                self.bad += 1
                del b[:1]
                continue
            payload = bytes(b[4:4 + n])
            del b[:n + 8]
            (self.records if payload.startswith(RECORD) else self.replies).append(payload)

    def poll(self):
        """Reads one piece if the board has something to say. True if it had."""
        need = self._need()
        if not self.pins.ready():
            return False
        while need > 0:
            step = min(need, CHUNK)
            self.buf += self.pins.transfer(bytes(step))
            need -= step
        self._need()
        return True

    def _wait(self, queue, timeout):
        deadline = None if timeout is None else time.monotonic() + timeout
        while not queue:
            if not self.poll():
                if deadline is not None and time.monotonic() > deadline:
                    return None
                time.sleep(0.0005)
        return queue.pop(0)

    # ---- the same methods as over USB

    def message(self, payload, timeout=1.0):
        self.replies.clear()
        n = struct.pack(">H", len(payload))
        crc = struct.pack(">I", zlib.crc32(n + payload))
        # The board may start talking just now, so what comes in is kept
        self.buf += self.pins.transfer(b"\xA6\x5C" + n + payload + crc)
        r = self._wait(self.replies, timeout)
        if r is None:
            raise IOError(f"no reply to {payload[:1]!r}")
        return r

    def cmd(self, payload, reply_len, expect=None):
        r = self.message(bytes(payload))
        if len(r) != reply_len or (expect is not None and r != expect):
            raise IOError(f"unexpected reply to {bytes(payload)!r}: {r!r} (expected {expect!r})")
        return r

    def set_baud(self, baud):
        pass

    def read_frame(self, timeout=None):
        p = self._wait(self.records, timeout)
        if p is None:
            return None
        n, pre, mask, decim, adc_div, ttime = struct.unpack(">HHBBBI", p[3:14])
        recs = struct.unpack(f">{n * 4}H", p[14:14 + n * 8])
        return {"n": n, "pre": pre, "mask": mask, "decim": decim, "adc_div": adc_div,
                "time": ttime, "raw": [recs[c::4] for c in range(4)]}

    # ---- only here

    def set_rearm(self, on):
        """Arm again by itself after every record."""
        self.cmd(b"R" + bytes([bool(on)]), 1, b"r")

    def disarm(self):
        self.cmd(b"D", 1, b"d")

    def pattern(self, seed):
        """One 32 kB test pattern. True if it came through without errors."""
        try:
            return len(self.message(b"K" + struct.pack(">H", seed), 2.0)) == 32768
        except IOError:
            return False
