// Trigger and record capture. No hardware access, so it also builds on a PC (test/).
#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef PICO_ON_DEVICE
#include "pico.h"
#endif
#ifndef __not_in_flash_func
#define __not_in_flash_func(f) f
#endif

#define RING_LOG2   14
#define RING_SIZE   (1u << RING_LOG2)        // samples per channel, 13.1 ms
#define RING_MASK   (RING_SIZE - 1u)
#define REC_LEN     4096u                    // records in a frame, 3.3 ms
#define SAMPLE_HZ   1250000u

typedef enum { CAP_IDLE, CAP_ARMED, CAP_POST, CAP_DONE } cap_state_t;

typedef struct {
    // Set by core 0, cleared by core 1
    volatile bool arm_req, force_req, release_req, disarm_req;
    // Set by core 0 (not while armed)
    volatile uint32_t threshold;             // in ADC codes (16 bit)
    volatile uint32_t pre;                   // records before the trigger, 0..4095
    // Set by core 1
    volatile cap_state_t state;
    volatile uint32_t count;                 // samples processed since start
    volatile uint32_t max_backlog;           // worst backlog in samples (ring = 16384)
    volatile bool overrun;
    uint32_t trig_count;                     // sample number of the trigger
    uint32_t trig_mask;                      // frame channels over the threshold, 0 = forced
    uint16_t csum;
    uint8_t  record[REC_LEN * 8];            // ready to send: ch0..ch3, big-endian
    // Private to core 1
    bool    force_pend, base_ready;
    int32_t base_fp[4];                      // baseline, 12 fraction bits
} capture_t;

// One ring per ADC channel A..D, two's complement samples, filled by DMA.
extern int16_t adc_ring[4][RING_SIZE];

extern const char capture_map[];        // microphones on J1..J4

void capture_init(capture_t *c);
// write_index: where the DMA writes next. Call again and again, at least every 10 ms.
void capture_run(capture_t *c, uint32_t write_index);
// Called at the trigger (true) and when the record is released (false).
void capture_strobe(bool on);
