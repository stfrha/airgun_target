"""Runs agt_acq_test.py over a simulated SPI bus against fake_board.
    fake_board ok /tmp/spi.sock &
    python3 spi_sim.py /tmp/spi.sock [bit error rate] link|rapid|grid|..."""
import pathlib, random, socket, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "pc"))
import agt_acq_test as t


class FakePins:
    def __init__(self, path, ber):
        self.s, self.ber = socket.socket(socket.AF_UNIX), ber
        self.s.connect(path)

    def speed(self, hz): pass

    def noise(self, data):
        if not self.ber: return data
        data = bytearray(data)
        for _ in range(sum(random.random() < self.ber * 8 * 64 for _ in range(len(data) // 64 + 1))):
            data[random.randrange(len(data))] ^= 1 << random.randrange(8)
        return bytes(data)

    def exchange(self, data):
        self.s.sendall(len(data).to_bytes(2, "big") + data)
        r = b""
        while len(r) < len(data) + 1: r += self.s.recv(65536)
        return r

    def transfer(self, data): return self.noise(self.exchange(self.noise(bytes(data)))[:-1])
    def ready(self): return self.exchange(b"")[0] == 1


path, *rest = sys.argv[1:]
ber = float(rest.pop(0)) if rest[0][0].isdigit() else 0
real = t.spi_board
t.spi_board = lambda hz: real(hz, FakePins(path, ber))
sys.argv = ["agt_acq_test.py", "--port", "spi"] + rest
t.main()
