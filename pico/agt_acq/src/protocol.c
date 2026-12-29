// Commands as in FW/agt_raw/README.md. B is accepted and ignored (no baud rate here),
// V too (no video switches). Extra commands: Q, L, X, R, D, K, see README.md.
#include "protocol.h"
#include "pulse.h"

#define CYCLES_PER_US 150u
#define PATTERN_LEN   32768u

static capture_t *cap;
static link_t *record_link;                   // the link that armed gets the record
static bool rearm;

void protocol_init(capture_t *c) {
    cap = c;
    record_link = NULL;
    rearm = false;
    cap->threshold = 500;
    cap->pre = 1024;
}

static void message(link_t *l, const void *data, size_t len) {
    l->begin();
    l->write(data, len);
    l->end();
}
static void reply(link_t *l, char ch) { message(l, &ch, 1); }
static uint32_t be16(const uint8_t *p) { return (uint32_t)p[0] << 8 | p[1]; }
static uint32_t be32(const uint8_t *p) { return be16(p) << 16 | be16(p + 2); }

static void pattern(link_t *l, uint32_t seed) {
    uint32_t x = seed | 0x10000u, words[64];
    l->begin();
    for (uint32_t n = 0; n < PATTERN_LEN; n += sizeof words) {
        for (int k = 0; k < 64; k++) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; words[k] = x; }
        l->write(words, sizeof words);
    }
    l->end();
}

static void execute(link_t *l) {
    const uint8_t *args = l->args;
    switch (l->cmd) {
    case 'I': message(l, "AGT1", 4); break;
    case 'S': {
        cap_state_t s = cap->state;
        uint8_t r[2] = {'S', (uint8_t)((s == CAP_ARMED || cap->arm_req) | (s == CAP_POST) << 1
                                       | (s == CAP_DONE) << 2)};
        message(l, r, 2);
        break;
    }
    case 'A':
    case 'F':
        if (!board_running()) { reply(l, '?'); break; }
        reply(l, l->cmd == 'A' ? 'a' : 'f');
        record_link = l;
        if (l->cmd == 'A') cap->arm_req = true; else cap->force_req = true;
        break;
    case 'D': rearm = false; cap->disarm_req = true; reply(l, 'd'); break;
    case 'R': rearm = args[0] != 0; reply(l, 'r'); break;
    case 'T': cap->threshold = be16(args); reply(l, 't'); break;
    case 'P': {
        uint32_t p = be16(args);
        cap->pre = p < REC_LEN ? p : REC_LEN - 1;
        reply(l, 'p');
        break;
    }
    case 'B': reply(l, be16(args) >= 8 ? 'b' : '?'); break;
    case 'V': reply(l, 'v'); break;
    case 'Q': {
        char text[400];
        int n = board_info(text, sizeof text);
        message(l, text, (size_t)n);
        break;
    }
    case 'K':
        if (l->packets) pattern(l, be16(args)); else reply(l, '?');
        break;
    case 'L': {
        uint32_t mv = be16(args);
        if (mv > 3000) { reply(l, '?'); break; }
        board_level(mv);
        reply(l, 'l');
        break;
    }
    case 'X': {
        uint32_t delay[4], words[PULSE_MAX_WORDS], width = be16(args);
        bool ok = board_running() && width >= 1 && width <= 10000;
        for (int ch = 0; ch < 4; ch++) {
            delay[ch] = be32(args + 2 + 4 * ch);
            if (delay[ch] != PULSE_OFF && delay[ch] > 10000u * CYCLES_PER_US) ok = false;
        }
        if (!ok) { reply(l, '?'); break; }
        reply(l, 'x');
        board_pulse(words, pulse_words(delay, width * CYCLES_PER_US, words));
        break;
    }
    default: reply(l, '?');
    }
}

void protocol_byte(link_t *l, uint8_t b, uint32_t now_ms) {
    if (l->need && now_ms - l->last_ms > 100) l->need = 0;   // forget half a command
    l->last_ms = now_ms;
    if (l->need == 0) {
        l->cmd = b;
        l->got = 0;
        switch (b) {
        case 'T': case 'P': case 'B': case 'L': case 'K': l->need = 2; break;
        case 'V': case 'R': l->need = 1; break;
        case 'X': l->need = 18; break;
        default: execute(l); return;
        }
        return;
    }
    l->args[l->got++] = b;
    if (l->got == l->need) { l->need = 0; execute(l); }
}

void protocol_poll(uint32_t now_ms) {
    link_t *l = record_link;
    if (!l || cap->state != CAP_DONE || cap->release_req) return;
    if (l->need && now_ms - l->last_ms > 100) l->need = 0;
    if (l->need || !l->ready()) return;
    uint32_t t = cap->trig_count;
    // DECIM 1 x ADC_DIV 32 at 40 MHz = 0.8 us, so agt_raw.py gets the time right
    uint8_t h[14] = {0xA5, 0x5A, 'D', REC_LEN >> 8, REC_LEN & 0xFF,
                     (uint8_t)(cap->pre >> 8), (uint8_t)cap->pre, (uint8_t)cap->trig_mask, 1, 32,
                     (uint8_t)(t >> 24), (uint8_t)(t >> 16), (uint8_t)(t >> 8), (uint8_t)t};
    uint8_t s[2] = {(uint8_t)(cap->csum >> 8), (uint8_t)cap->csum};
    l->begin();
    l->write(h, sizeof h);
    l->write(cap->record, sizeof cap->record);
    l->write(s, 2);
    l->end();
    cap->release_req = true;                  // must come before arm_req
    if (rearm) cap->arm_req = true;
}
