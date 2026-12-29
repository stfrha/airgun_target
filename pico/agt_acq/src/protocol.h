// AGT1 commands and records. No hardware access, so it also builds on a PC (test/).
#pragma once
#include "capture.h"
#include <stddef.h>

// A way to the host: USB, or SPI to the Raspberry Pi. Each has its own command parser.
typedef struct {
    void (*begin)(void);                      // start of a message
    void (*write)(const void *data, size_t len);
    void (*end)(void);
    bool (*ready)(void);                      // a new message can start now
    bool packets;                             // messages keep their boundaries
    uint8_t cmd, args[18];
    int need, got;
    uint32_t last_ms;
} link_t;

void protocol_init(capture_t *c);
void protocol_byte(link_t *link, uint8_t b, uint32_t now_ms);
void protocol_poll(uint32_t now_ms);          // sends a finished record

// Supplied by main.c, or by the PC test
bool board_running(void);                     // the ADC is configured and streaming
int  board_info(char *text, size_t size);     // one line of text, returns its length
void board_level(uint32_t millivolt);
void board_pulse(const uint32_t *words, int count);
