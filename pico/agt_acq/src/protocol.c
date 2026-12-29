// Commands as in FW/agt_raw/README.md. B is accepted and ignored (USB has no baud
// rate), V too (no video switches). Extra commands: Q, L, X, see README.md.
#include "protocol.h"
#include "pulse.h"

#define CYCLES_PER_US 150u

static capture_t *cap;
static uint8_t cmd, args[18];
static int need, got;
static uint32_t last_ms;

void protocol_init(capture_t *c) {
    cap = c;
    need = got = 0;
    cap->threshold = 500;
    cap->pre = 1024;
}

static void reply(char ch) { link_write(&ch, 1); }
static uint32_t be16(const uint8_t *p) { return (uint32_t)p[0] << 8 | p[1]; }
static uint32_t be32(const uint8_t *p) { return be16(p) << 16 | be16(p + 2); }

static void execute(void) {
    switch (cmd) {
    case 'I': link_write("AGT1", 4); break;
    case 'S': {
        cap_state_t s = cap->state;
        uint8_t r[2] = {'S', (uint8_t)((s == CAP_ARMED || cap->arm_req) | (s == CAP_POST) << 1
                                       | (s == CAP_DONE) << 2)};
        link_write(r, 2);
        break;
    }
    case 'A':
        if (!board_running()) { reply('?'); break; }
        reply('a');
        cap->arm_req = true;
        break;
    case 'F':
        if (!board_running()) { reply('?'); break; }
        reply('f');
        cap->force_req = true;
        break;
    case 'T': cap->threshold = be16(args); reply('t'); break;
    case 'P': {
        uint32_t p = be16(args);
        cap->pre = p < REC_LEN ? p : REC_LEN - 1;
        reply('p');
        break;
    }
    case 'B': reply(be16(args) >= 8 ? 'b' : '?'); break;
    case 'V': reply('v'); break;
    case 'Q': {
        char text[400];
        int n = board_info(text, sizeof text);
        link_write(text, (size_t)n);
        break;
    }
    case 'L': {
        uint32_t mv = be16(args);
        if (mv > 3000) { reply('?'); break; }
        board_level(mv);
        reply('l');
        break;
    }
    case 'X': {
        uint32_t delay[4], words[PULSE_MAX_WORDS], width = be16(args);
        bool ok = board_running() && width >= 1 && width <= 10000;
        for (int ch = 0; ch < 4; ch++) {
            delay[ch] = be32(args + 2 + 4 * ch);
            if (delay[ch] != PULSE_OFF && delay[ch] > 10000u * CYCLES_PER_US) ok = false;
        }
        if (!ok) { reply('?'); break; }
        reply('x');
        board_pulse(words, pulse_words(delay, width * CYCLES_PER_US, words));
        break;
    }
    default: reply('?');
    }
}

void protocol_byte(uint8_t b, uint32_t now_ms) {
    if (need && now_ms - last_ms > 100) need = 0;            // forget half a command
    last_ms = now_ms;
    if (need == 0) {
        cmd = b;
        got = 0;
        switch (b) {
        case 'T': case 'P': case 'B': case 'L': need = 2; break;
        case 'V': need = 1; break;
        case 'X': need = 18; break;
        default: execute(); return;
        }
        return;
    }
    args[got++] = b;
    if (got == need) { need = 0; execute(); }
}

void protocol_poll(uint32_t now_ms) {
    if (need && now_ms - last_ms > 100) need = 0;
    if (need || cap->state != CAP_DONE || cap->release_req) return;
    uint32_t t = cap->trig_count;
    // DECIM 1 x ADC_DIV 32 at 40 MHz = 0.8 us, so agt_raw.py gets the time right
    uint8_t h[14] = {0xA5, 0x5A, 'D', REC_LEN >> 8, REC_LEN & 0xFF,
                     (uint8_t)(cap->pre >> 8), (uint8_t)cap->pre, (uint8_t)cap->trig_mask, 1, 32,
                     (uint8_t)(t >> 24), (uint8_t)(t >> 16), (uint8_t)(t >> 8), (uint8_t)t};
    uint8_t s[2] = {(uint8_t)(cap->csum >> 8), (uint8_t)cap->csum};
    link_write(h, sizeof h);
    link_write(cap->record, sizeof cap->record);
    link_write(s, 2);
    cap->release_req = true;
}
