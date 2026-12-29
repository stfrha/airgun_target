#include "pulse.h"

int pulse_words(const uint32_t delay[4], uint32_t width, uint32_t words[PULSE_MAX_WORDS]) {
    uint32_t when[8];
    uint8_t bit[8];
    int n = 0;
    for (int ch = 0; ch < 4; ch++) {
        if (delay[ch] == PULSE_OFF) continue;
        for (int edge = 0; edge < 2; edge++) {
            uint32_t t = delay[ch] + (edge ? width : 0);
            int k = n++;
            for (; k > 0 && when[k - 1] > t; k--) { when[k] = when[k - 1]; bit[k] = bit[k - 1]; }
            when[k] = t;
            bit[k] = (uint8_t)(1u << ch);
        }
    }
    int count = 0;
    uint32_t pattern = 0;
    for (int k = 0; k < n;) {
        uint32_t t = when[k];
        // A step lasts at least 3 cycles (20 ns): closer edges go together
        while (k < n && when[k] - t < 3) pattern ^= bit[k++];
        uint32_t hold = k < n ? when[k] - t - 3 : 0;
        words[count++] = pattern | hold << 4;
    }
    return count;
}
