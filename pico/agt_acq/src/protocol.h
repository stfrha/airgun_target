// AGT1 commands and frames. No hardware access, so it also builds on a PC (test/).
#pragma once
#include "capture.h"
#include <stddef.h>

void protocol_init(capture_t *c);
void protocol_byte(uint8_t b, uint32_t now_ms);
void protocol_poll(uint32_t now_ms);          // sends a finished record

// Supplied by main.c, or by the PC test
void link_write(const void *data, size_t len);
bool board_running(void);                     // the ADC is configured and streaming
int  board_info(char *text, size_t size);     // one line of text, returns its length
void board_level(uint32_t millivolt);
void board_pulse(const uint32_t *words, int count);
