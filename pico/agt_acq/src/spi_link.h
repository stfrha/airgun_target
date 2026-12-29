// Packets between the Pico (SPI peripheral) and the Raspberry Pi. No hardware access.
//
// Packet, both ways: A6 5C, length (2, big-endian), payload, CRC-32 (4, big-endian, as zlib.crc32
// over length and payload). Everything between packets is ignored, so it doesn't matter what
// either side clocks out while it only listens.
#pragma once
#include "protocol.h"

extern link_t spi_link;
void spi_link_init(void);
void spi_link_rx(uint8_t b);                  // every byte the Pi clocks in
void spi_link_poll(uint32_t now_ms);          // runs waiting commands when it can answer

// Supplied by main.c, or by the PC test
void spi_hw_send(const uint8_t *data, size_t len);  // and raise DATA_RDY
bool spi_hw_busy(void);                       // the last packet is not fully read yet
