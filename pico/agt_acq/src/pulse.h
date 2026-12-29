// Test pulses: turns four delays and a width into words for the PIO program.
#pragma once
#include <stdint.h>
#define PULSE_OFF 0xFFFFFFFFu
#define PULSE_MAX_WORDS 8
// Times in PIO cycles. Returns the number of words, 0 if nothing is to be done.
// Word: bits 3..0 = TEST_A..D, bits 31..4 = cycles to hold that pattern, minus 3.
int pulse_words(const uint32_t delay[4], uint32_t width, uint32_t words[PULSE_MAX_WORDS]);
