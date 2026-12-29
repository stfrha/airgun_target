#include "spi_link.h"
#include <string.h>

#define MAX_CMD 32u
#define QUEUE   4u

static uint8_t tx[4 + 14 + REC_LEN * 8 + 2 + 4];
static size_t tx_len;
static uint32_t tx_crc, crc_table[256];
static uint8_t rx[4 + MAX_CMD + 4];
static size_t rx_len;
static struct { uint8_t len, data[MAX_CMD]; } queue[QUEUE];
static uint32_t q_in, q_out;

static uint32_t crc(uint32_t c, const uint8_t *p, size_t n) {
    while (n--) c = crc_table[(c ^ *p++) & 0xFF] ^ c >> 8;
    return c;
}
static void put32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v;
}

static void s_begin(void) { tx_len = 4; }
static void s_write(const void *data, size_t len) {
    if (len > sizeof tx - 4 - tx_len) len = sizeof tx - 4 - tx_len;
    memcpy(tx + tx_len, data, len);
    tx_len += len;
}
static void s_end(void) {
    size_t n = tx_len - 4;
    tx[0] = 0xA6; tx[1] = 0x5C; tx[2] = (uint8_t)(n >> 8); tx[3] = (uint8_t)n;
    tx_crc = ~crc(~0u, tx + 2, tx_len - 2);
    put32(tx + tx_len, tx_crc);
    spi_hw_send(tx, tx_len + 4);
}
static bool s_ready(void) { return !spi_hw_busy(); }

link_t spi_link = {.begin = s_begin, .write = s_write, .end = s_end, .ready = s_ready,
                   .packets = true};

void spi_link_init(void) {
    for (uint32_t n = 0; n < 256; n++) {
        uint32_t c = n;
        for (int k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320u ^ c >> 1 : c >> 1;
        crc_table[n] = c;
    }
    rx_len = 0;
    q_in = q_out = 0;
}

void spi_link_rx(uint8_t b) {
    if (rx_len == 0 && b != 0xA6) return;     // the usual case: zeros while the Pi reads
    rx[rx_len++] = b;
    while (rx_len) {
        size_t n = rx_len >= 4 ? (size_t)rx[2] << 8 | rx[3] : 1;
        bool bad = rx[0] != 0xA6 || (rx_len >= 2 && rx[1] != 0x5C) || n == 0 || n > MAX_CMD;
        if (!bad && (rx_len < 4 || rx_len < n + 8)) return;
        size_t drop = 1;                      // bad: look for the next start
        if (!bad) {
            uint8_t want[4];
            put32(want, ~crc(~0u, rx + 2, n + 2));
            if (!memcmp(want, rx + 4 + n, 4)) {
                if (q_in - q_out < QUEUE) {
                    queue[q_in % QUEUE].len = (uint8_t)n;
                    memcpy(queue[q_in % QUEUE].data, rx + 4, n);
                    q_in++;
                }
                drop = n + 8;
            }
        }
        rx_len -= drop;
        memmove(rx, rx + drop, rx_len);
    }
}

void spi_link_poll(uint32_t now_ms) {
    if (q_in == q_out || spi_hw_busy()) return;
    spi_link.need = 0;                        // one whole command per packet
    for (uint32_t k = 0; k < queue[q_out % QUEUE].len; k++)
        protocol_byte(&spi_link, queue[q_out % QUEUE].data[k], now_ms);
    q_out++;
}
