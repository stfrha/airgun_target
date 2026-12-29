// Behaves like FW/agt_raw/src/agt_capture.vhd:
// * a baseline per channel follows the slow level (time constant 4096 samples),
//   except while the part after the trigger is recorded
// * armed: the first sample more than 'threshold' from the baseline on any
//   channel is the trigger, and becomes record number 'pre'
// * one record per arm command
// Difference: the ring always holds the past, so there is no wait after arming.
#include "capture.h"

#define BLOCK 16u          // baseline update interval in samples
#define GUARD 4u           // the four DMA channels are never further apart than this

// Frame order ch0..ch3 = UR, LR, LL, UL. Which ADC channel (J1..J4 = A..D) each
// microphone is on: the cable order in the printed box (claude/box-cad.md, v42).
static const uint8_t frame_to_adc[4] = {2, 3, 0, 1};
const char capture_map[] = "LL,UL,UR,LR";            // the same, in order J1..J4

void capture_init(capture_t *c) {
    c->arm_req = c->force_req = c->release_req = c->disarm_req = false;
    c->state = CAP_IDLE;
    c->count = 0;
    c->max_backlog = 0;
    c->overrun = false;
    c->force_pend = c->base_ready = false;
}

static void __not_in_flash_func(make_record)(capture_t *c) {
    uint32_t start = c->trig_count - c->pre;
    uint32_t sum = 0;
    uint8_t *out = c->record;
    for (uint32_t n = 0; n < REC_LEN; n++) {
        uint32_t i = (start + n) & RING_MASK;
        for (int ch = 0; ch < 4; ch++) {
            // Offset binary (0 V = 32768), as agt_raw.py expects unsigned values
            uint32_t v = (uint16_t)adc_ring[frame_to_adc[ch]][i] ^ 0x8000u;
            *out++ = (uint8_t)(v >> 8);
            *out++ = (uint8_t)v;
            sum += (v >> 8) + (v & 0xFFu);
        }
    }
    c->csum = (uint16_t)sum;
}

static void __not_in_flash_func(requests)(capture_t *c) {
    if (c->release_req) {
        if (c->state == CAP_DONE) {
            c->state = CAP_IDLE;
            capture_strobe(false);
        }
        c->release_req = false;
    }
    if (c->disarm_req) {                      // a record already triggered still comes
        if (c->state == CAP_ARMED) c->state = CAP_IDLE;
        c->disarm_req = false;
    }
    if (c->arm_req) {
        if (c->state == CAP_IDLE) {
            c->force_pend = false;
            c->state = CAP_ARMED;
        }
        c->arm_req = false;
    }
    if (c->force_req) {                       // arms first if idle
        if (c->state == CAP_IDLE || c->state == CAP_ARMED) {
            c->force_pend = true;
            c->state = CAP_ARMED;
        }
        c->force_req = false;
    }
}

void __not_in_flash_func(capture_run)(capture_t *c, uint32_t write_index) {
    uint32_t backlog = (write_index - c->count) & RING_MASK;
    if (backlog > c->max_backlog) c->max_backlog = backlog;
    if (backlog > RING_SIZE - 1024u) c->overrun = true;

    while (backlog >= BLOCK + GUARD) {
        backlog -= BLOCK;
        if (c->arm_req || c->force_req || c->release_req || c->disarm_req) requests(c);

        uint32_t i0 = c->count & RING_MASK;    // blocks never wrap: 16384 / 16 is whole
        if (!c->base_ready) {
            for (int a = 0; a < 4; a++) c->base_fp[a] = (int32_t)adc_ring[a][i0] * 4096;
            c->base_ready = true;
        }

        // Look for the trigger in this block
        if (c->state == CAP_ARMED) {
            uint32_t first = BLOCK, thr = c->threshold;
            int32_t low[4];
            for (int a = 0; a < 4; a++) {
                low[a] = (c->base_fp[a] >> 12) - (int32_t)thr;
                const int16_t *s = &adc_ring[a][i0];
                for (uint32_t n = 0; n < first; n++)
                    if ((uint32_t)(s[n] - low[a]) > 2u * thr) first = n;
            }
            if (c->force_pend || first < BLOCK) {
                if (first == BLOCK) first = 0;
                uint32_t mask = 0;
                for (int ch = 0; ch < 4; ch++) {
                    int a = frame_to_adc[ch];
                    if ((uint32_t)(adc_ring[a][i0 + first] - low[a]) > 2u * thr) mask |= 1u << ch;
                }
                c->force_pend = false;
                c->trig_mask = mask;
                c->trig_count = c->count + first;
                c->state = CAP_POST;
                capture_strobe(true);
            }
        }

        if (c->state != CAP_POST) {
            for (int a = 0; a < 4; a++) {
                const int16_t *s = &adc_ring[a][i0];
                int32_t sum = 0;
                for (uint32_t n = 0; n < BLOCK; n++) sum += s[n];
                c->base_fp[a] += sum - (c->base_fp[a] >> 8);       // 16 samples x 2^-12
            }
        }
        c->count += BLOCK;

        if (c->state == CAP_POST &&
            c->count - c->trig_count >= REC_LEN - c->pre) {
            make_record(c);
            c->state = CAP_DONE;
            return;                             // read the write index again
        }
    }
}
