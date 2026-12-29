// A simulated board on a pseudo terminal: the real capture.c, protocol.c and
// pulse.c with made-up samples. Prints the port name. Usage: fake_board [fault]
//   cc -O2 -I../src fake_board.c ../src/capture.c ../src/protocol.c ../src/pulse.c -lm -lutil
#include "protocol.h"
#include "pulse.h"
#include <fcntl.h>
#include <math.h>
#include <pty.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

int16_t adc_ring[4][RING_SIZE];
static capture_t cap;
static int fd, swap;
static double now_us, level;
static struct { double t; int ch, sign; } ev[64];
static int evn;

void capture_strobe(bool on) { (void)on; }
void link_write(const void *d, size_t n) {
    const char *p = d;
    while (n) { ssize_t k = write(fd, p, n); if (k > 0) { p += k; n -= (size_t)k; } else usleep(200); }
}
bool board_running(void) { return true; }
int board_info(char *t, size_t s) {
    return snprintf(t, s, "fw=sim adc=running rate=1250000 spread=0 fifo_overflow=0 "
                          "backlog_max=%u overrun=%d\n", cap.max_backlog, cap.overrun);
}
void board_level(uint32_t mv) { level = mv / 1000.0; }
void board_pulse(const uint32_t *w, int n) {
    double t = now_us + 1; unsigned old = 0; evn = 0;
    for (int k = 0; k < n; k++) {
        for (int c = 0; c < 4; c++) if ((w[k] ^ old) >> c & 1) {
            ev[evn].t = t; ev[evn].ch = c; ev[evn++].sign = w[k] >> c & 1 ? 1 : -1;
        }
        old = w[k] & 15; t += ((w[k] >> 4) + 3) / 150.0;
    }
}
static double gauss(void) {
    return sqrt(-2 * log((rand() + 1.0) / (RAND_MAX + 2.0))) * cos(6.2832 * rand() / RAND_MAX);
}
int main(int argc, char **argv) {
    swap = argc > 1 && !strcmp(argv[1], "swap");
    int slave; char name[100]; struct termios tio;
    memset(&tio, 0, sizeof tio); cfmakeraw(&tio);
    openpty(&fd, &slave, name, &tio, NULL);
    fcntl(fd, F_SETFL, O_NONBLOCK);
    puts(name); fflush(stdout);
    static const double rest[4] = {150, 163, 123, 147};
    capture_init(&cap); protocol_init(&cap);
    uint32_t w = 0; struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
    for (;;) {
        clock_gettime(CLOCK_MONOTONIC, &b);
        double real = (b.tv_sec - a.tv_sec) * 1e6 + (b.tv_nsec - a.tv_nsec) / 1e3;
        if (now_us > real) usleep(200);
        for (int n = 0; n < 40 && now_us < real; n++) {
            for (int k = 0; k < 64; k++, w++, now_us += 0.8)
                for (int c = 0; c < 4; c++) {
                    int src = swap && c < 2 ? 1 - c : c;
                    double v = rest[c] + 2 * gauss();
                    for (int e = 0; e < evn; e++) if (ev[e].ch == src && now_us > ev[e].t) {
                        double d = now_us - ev[e].t;
                        v -= ev[e].sign * 11500 * level * exp(-d / 180) * (1 - exp(-d / 1.5) * (1 + d / 1.5));
                    }
                    adc_ring[c][w & RING_MASK] = (int16_t)fmax(-32768, fmin(32767, round(v)));
                }
            capture_run(&cap, w & RING_MASK);
        }
        uint32_t ms = (uint32_t)(now_us / 1000);
        uint8_t ch;
        while (read(fd, &ch, 1) == 1) { protocol_byte(ch, ms); capture_run(&cap, w & RING_MASK); }
        protocol_poll(ms);
    }
}
