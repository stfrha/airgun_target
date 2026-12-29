// AGT Acquisition Board rev2 firmware for the Raspberry Pi Pico 2.
//
// Core 0: USB commands, supplies, test pulses.  Core 1: trigger and records.
// SPI0 answers the Raspberry Pi, GP20 = DATA_RDY tells it that a packet waits.
// PIO0 + DMA read the AD7380-4 without any CPU time. See README.md.
#include "agt_acq.pio.h"
#include "capture.h"
#include "protocol.h"
#include "pulse.h"
#include "spi_link.h"

#include <stdio.h>
#include "hardware/adc.h"
#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/pio.h"
#include "hardware/pwm.h"
#include "hardware/spi.h"
#include "hardware/structs/bus_ctrl.h"
#include "pico/multicore.h"
#include "pico/stdio/driver.h"
#include "pico/stdio_usb.h"
#include "pico/stdlib.h"

#define FW_VERSION "0.3"

enum {
    PIN_SCLK = 2, PIN_CS = 3, PIN_SDOA = 4, PIN_SDI = 8, PIN_PWR_EN = 9, PIN_REF_EN = 10,
    PIN_STROBE = 11, PIN_TEST_A = 12, PIN_SPI_RX = 16, PIN_SPI_CS = 17, PIN_SPI_SCK = 18,
    PIN_SPI_TX = 19, PIN_DATA_RDY = 20, PIN_LEVEL = 22, PIN_VIN = 26, PIN_LED = 28
};
#define VIN_ON_MV   8000u         // start the ADC above this
#define VIN_OFF_MV  7000u         // stop it below this
#define PICO_3V3_MV 3260u         // measured on Alpha, sets the scale of L and VIN
#define PULSE_SM    0u            // on PIO1

int16_t adc_ring[4][RING_SIZE] __attribute__((aligned(sizeof(int16_t) * RING_SIZE)));
static capture_t cap;
static int dma_ch[4];
static bool running;
static uint32_t vin_mv, start_errors, starts;

// ---------------------------------------------------------------- core 1

void __not_in_flash_func(capture_strobe)(bool on) { gpio_put(PIN_STROBE, on); }

static void __not_in_flash_func(core1_main)(void) {
    const uint32_t base = (uint32_t)adc_ring[3];
    while (true)
        capture_run(&cap, (dma_hw->ch[dma_ch[3]].write_addr - base) / 2u);
}

// ---------------------------------------------------------------- ADC

static void adc_pins(PIO pio, uint sm) {
    pio_sm_set_pins_with_mask(pio, sm, 1u << PIN_CS, 1u << PIN_CS | 1u << PIN_SCLK);
    pio_sm_set_consecutive_pindirs(pio, sm, PIN_SCLK, 2, true);
    pio_gpio_init(pio, PIN_CS);
    pio_gpio_init(pio, PIN_SCLK);
}

static uint32_t adc_frame(uint32_t word) {
    pio_sm_put_blocking(pio0, 0, word << 16);
    return pio_sm_get_blocking(pio0, 0) & 0xFFFFu;
}

static uint32_t adc_read_reg(uint32_t addr) {
    adc_frame(addr << 12);
    return adc_frame(0);
}

// Configures the ADC. Returns the number of errors, 0 = good.
static uint32_t adc_configure(void) {
    uint offset = pio_add_program(pio0, &adc_cmd_program);
    pio_sm_config c = adc_cmd_program_get_default_config(offset);
    sm_config_set_sideset_pins(&c, PIN_SCLK);
    sm_config_set_out_pins(&c, PIN_SDI, 1);
    sm_config_set_in_pins(&c, PIN_SDOA);
    sm_config_set_out_shift(&c, false, false, 32);
    sm_config_set_in_shift(&c, false, false, 32);
    adc_pins(pio0, 0);
    pio_sm_set_consecutive_pindirs(pio0, 0, PIN_SDI, 1, true);
    pio_gpio_init(pio0, PIN_SDI);
    pio_sm_init(pio0, 0, offset, &c);
    pio_sm_set_enabled(pio0, 0, true);

    uint32_t errors = 0;
    adc_frame(0xA0FF);                              // hard reset
    sleep_ms(10);
    if (adc_read_reg(3) & 0x100) errors++;          // SETUP_F
    adc_frame(0x9000);                              // normal mode, no oversampling
    adc_frame(0xA200);                              // one data line per channel
    uint32_t value = 0xA5A;
    for (int n = 0; n < 1000; n++) {                // alert-low register as a mirror
        adc_frame(0xC000 | value);
        if ((adc_read_reg(4) & 0xFFF) != value) errors++;
        value = (value * 1229 + 577) & 0xFFF;
    }
    adc_frame(0xC800);
    if ((adc_read_reg(1) & 0xFFF) != 0) errors++;
    if ((adc_read_reg(2) & 0x300) != 0x200) errors++;

    pio_sm_set_enabled(pio0, 0, false);
    pio_remove_program(pio0, &adc_cmd_program, offset);
    gpio_init(PIN_SDI);                             // low from here on = no command
    gpio_set_dir(PIN_SDI, GPIO_OUT);
    return errors;
}

static uint stream_offset;

static void stream_start(void) {
    stream_offset = pio_add_program(pio0, &adc_stream_program);
    for (uint sm = 0; sm < 4; sm++) {
        pio_sm_config c = adc_stream_program_get_default_config(stream_offset);
        sm_config_set_sideset_pins(&c, PIN_SCLK);
        sm_config_set_in_pins(&c, PIN_SDOA + sm);
        sm_config_set_in_shift(&c, false, true, 16);
        sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
        adc_pins(pio0, sm);
        pio_sm_init(pio0, sm, stream_offset, &c);

        dma_channel_config d = dma_channel_get_default_config((uint)dma_ch[sm]);
        channel_config_set_transfer_data_size(&d, DMA_SIZE_16);
        channel_config_set_read_increment(&d, false);
        channel_config_set_write_increment(&d, true);
        channel_config_set_ring(&d, true, RING_LOG2 + 1);
        channel_config_set_dreq(&d, pio_get_dreq(pio0, sm, false));
        channel_config_set_high_priority(&d, true);
        dma_channel_configure((uint)dma_ch[sm], &d, adc_ring[sm], &pio0->rxf[sm],
                              dma_encode_endless_transfer_count(), true);
    }
    pio0->fdebug = 0xFu << PIO_FDEBUG_RXSTALL_LSB;  // clear the overflow flags
    pio_enable_sm_mask_in_sync(pio0, 0xF);
}

static void board_start(void) {
    starts++;
    gpio_put(PIN_PWR_EN, true);
    sleep_ms(5);
    gpio_put(PIN_REF_EN, true);
    sleep_ms(20);
    start_errors = adc_configure();
    if (start_errors) {                             // try again at the next poll
        gpio_put(PIN_REF_EN, false);
        sleep_ms(50);
        gpio_put(PIN_PWR_EN, false);
        sleep_ms(500);
        return;
    }
    capture_init(&cap);
    stream_start();
    sleep_ms(1000);                                 // VOCM and the 1 uF capacitors settle
    // Wrapping is harmless: start at the write position the ring has now
    cap.count = (dma_hw->ch[dma_ch[3]].write_addr - (uint32_t)adc_ring[3]) / 2u & ~15u;
    multicore_launch_core1(core1_main);
    running = true;
}

static void board_stop(void) {
    running = false;
    multicore_reset_core1();
    pio_set_sm_mask_enabled(pio0, 0xF, false);
    for (int k = 0; k < 4; k++) dma_channel_abort((uint)dma_ch[k]);
    pio_remove_program(pio0, &adc_stream_program, stream_offset);
    pwm_set_gpio_level(PIN_LEVEL, 0);
    gpio_put(PIN_REF_EN, false);
    sleep_ms(50);
    gpio_put(PIN_PWR_EN, false);
    gpio_put(PIN_STROBE, false);
    capture_init(&cap);
}

static void read_vin(void) {
    uint32_t sum = 0;
    for (int n = 0; n < 64; n++) sum += adc_read();
    vin_mv = (uint32_t)((uint64_t)sum * PICO_3V3_MV * 78u / (64u * 4096u * 10u));  // 68k/10k
}

// ---------------------------------------------------------------- for protocol.c

static void usb_write(const void *data, size_t len) { stdio_usb.out_chars(data, (int)len); }
static void usb_mark(void) {}
static bool usb_ready(void) { return true; }
static link_t usb_link = {.begin = usb_mark, .write = usb_write, .end = usb_mark,
                          .ready = usb_ready, .packets = false};

bool board_running(void) { return running; }

void board_level(uint32_t mv) {
    uint32_t top = pwm_hw->slice[pwm_gpio_to_slice_num(PIN_LEVEL)].top + 1u;
    pwm_set_gpio_level(PIN_LEVEL, (uint16_t)((mv * top + PICO_3V3_MV / 2) / PICO_3V3_MV));
}

void board_pulse(const uint32_t *words, int count) {
    // Eight words fit in the FIFO, so the whole pulse is loaded before it starts
    pio_sm_set_enabled(pio1, PULSE_SM, false);
    for (int n = 0; n < count; n++) pio_sm_put(pio1, PULSE_SM, words[n]);
    pio_sm_set_enabled(pio1, PULSE_SM, true);
}

int board_info(char *text, size_t size) {
    uint32_t spread = 0, stall = 0, rate = 0;
    if (running) {
        uint32_t w[4], save = save_and_disable_interrupts();
        for (int k = 0; k < 4; k++)
            w[k] = (dma_hw->ch[dma_ch[k]].write_addr - (uint32_t)adc_ring[k]) / 2u;
        restore_interrupts(save);
        spread = (w[3] - w[0]) & RING_MASK;
        if (spread > RING_SIZE / 2) spread = RING_SIZE - spread;
        stall = pio0->fdebug >> PIO_FDEBUG_RXSTALL_LSB & 0xFu;
        uint32_t n0 = cap.count, t0 = time_us_32();
        sleep_ms(100);
        uint32_t n1 = cap.count, t1 = time_us_32();
        rate = (uint32_t)((uint64_t)(n1 - n0) * 1000000u / (t1 - t0));
    }
    return snprintf(text, size,
        "fw=%s adc=%s vin_mv=%lu start_errors=%lu starts=%lu rate=%lu spread=%lu "
        "fifo_overflow=%lu backlog_max=%lu overrun=%d threshold=%lu pre=%lu mics=%s\n",
        FW_VERSION, running ? "running" : vin_mv < VIN_ON_MV ? "no_9V" : "fault",
        (unsigned long)vin_mv, (unsigned long)start_errors, (unsigned long)starts,
        (unsigned long)rate, (unsigned long)spread, (unsigned long)stall,
        (unsigned long)cap.max_backlog, cap.overrun,
        (unsigned long)cap.threshold, (unsigned long)cap.pre, capture_map);
}

// ---------------------------------------------------------------- SPI to the Raspberry Pi

#define SPI_RING_LOG2 12
static uint8_t spi_ring[1u << SPI_RING_LOG2] __attribute__((aligned(1u << SPI_RING_LOG2)));
static uint32_t spi_tail;
static int spi_rx_dma, spi_tx_dma;

static void spi_start(void) {
    // Peripheral mode needs clk_peri >= 12 x SCLK: 150 MHz allows 12.5 MHz
    clock_configure_undivided(clk_peri, 0, CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLKSRC_PLL_SYS,
                              150 * MHZ);
    spi_init(spi0, 1 * MHZ);
    spi_set_format(spi0, 8, SPI_CPOL_1, SPI_CPHA_1, SPI_MSB_FIRST);     // mode 3
    spi_set_slave(spi0, true);
    for (uint pin = PIN_SPI_RX; pin <= PIN_SPI_TX; pin++) gpio_set_function(pin, GPIO_FUNC_SPI);
    gpio_pull_up(PIN_SPI_CS);                       // not selected without a Pi
    gpio_pull_up(PIN_SPI_SCK);

    spi_rx_dma = dma_claim_unused_channel(true);
    spi_tx_dma = dma_claim_unused_channel(true);
    dma_channel_config d = dma_channel_get_default_config((uint)spi_rx_dma);
    channel_config_set_transfer_data_size(&d, DMA_SIZE_8);
    channel_config_set_read_increment(&d, false);
    channel_config_set_write_increment(&d, true);
    channel_config_set_ring(&d, true, SPI_RING_LOG2);
    channel_config_set_dreq(&d, spi_get_dreq(spi0, false));
    dma_channel_configure((uint)spi_rx_dma, &d, spi_ring, &spi_get_hw(spi0)->dr,
                          dma_encode_endless_transfer_count(), true);
    spi_link_init();
}

void spi_hw_send(const uint8_t *data, size_t len) {
    dma_channel_config d = dma_channel_get_default_config((uint)spi_tx_dma);
    channel_config_set_transfer_data_size(&d, DMA_SIZE_8);
    channel_config_set_dreq(&d, spi_get_dreq(spi0, true));
    channel_config_set_read_increment(&d, true);
    channel_config_set_write_increment(&d, false);
    dma_channel_configure((uint)spi_tx_dma, &d, &spi_get_hw(spi0)->dr, data, len, true);
    while (spi_get_hw(spi0)->sr & SPI_SSPSR_TFE_BITS) tight_loop_contents();
    gpio_put(PIN_DATA_RDY, true);
}

bool spi_hw_busy(void) {
    if (dma_channel_is_busy((uint)spi_tx_dma) || !(spi_get_hw(spi0)->sr & SPI_SSPSR_TFE_BITS))
        return true;
    gpio_put(PIN_DATA_RDY, false);
    return false;
}

static void spi_poll(uint32_t now) {
    uint32_t head = dma_hw->ch[spi_rx_dma].write_addr - (uint32_t)spi_ring;
    while (spi_tail != head) {
        spi_link_rx(spi_ring[spi_tail]);
        spi_tail = (spi_tail + 1) & ((1u << SPI_RING_LOG2) - 1);
    }
    spi_hw_busy();                                  // lowers DATA_RDY when all is read
    spi_link_poll(now);
}

// ---------------------------------------------------------------- start

static void out_pin(uint pin, bool level) {
    gpio_init(pin);
    gpio_put(pin, level);
    gpio_set_dir(pin, GPIO_OUT);
}

int main(void) {
    set_sys_clock_khz(150000, true);
    out_pin(PIN_PWR_EN, false);
    out_pin(PIN_REF_EN, false);
    out_pin(PIN_SCLK, false);
    out_pin(PIN_CS, true);
    out_pin(PIN_SDI, false);
    out_pin(PIN_STROBE, false);
    out_pin(PIN_LED, false);
    out_pin(PIN_DATA_RDY, false);
    for (uint k = 0; k < 4; k++) {
        gpio_init(PIN_SDOA + k);
        dma_ch[k] = dma_claim_unused_channel(true);
    }
    bus_ctrl_hw->priority = BUSCTRL_BUS_PRIORITY_DMA_W_BITS | BUSCTRL_BUS_PRIORITY_DMA_R_BITS;

    adc_init();                                     // the Pico's own ADC, for VIN
    adc_gpio_init(PIN_VIN);
    adc_select_input(PIN_VIN - 26);

    gpio_set_function(PIN_LEVEL, GPIO_FUNC_PWM);
    pwm_config p = pwm_get_default_config();
    pwm_config_set_wrap(&p, 1499);                  // 100 kHz
    pwm_init(pwm_gpio_to_slice_num(PIN_LEVEL), &p, true);

    uint offset = pio_add_program(pio1, &test_pulse_program);
    pio_sm_config c = test_pulse_program_get_default_config(offset);
    sm_config_set_out_pins(&c, PIN_TEST_A, 4);
    sm_config_set_out_shift(&c, true, true, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);
    pio_sm_set_pins_with_mask(pio1, PULSE_SM, 0, 0xFu << PIN_TEST_A);
    pio_sm_set_consecutive_pindirs(pio1, PULSE_SM, PIN_TEST_A, 4, true);
    for (uint k = 0; k < 4; k++) pio_gpio_init(pio1, PIN_TEST_A + k);
    pio_sm_init(pio1, PULSE_SM, offset, &c);

    capture_init(&cap);
    protocol_init(&cap);
    spi_start();
    stdio_usb_init();

    uint32_t next_vin = 0;
    while (true) {
        uint32_t now = to_ms_since_boot(get_absolute_time());
        int b = getchar_timeout_us(0);
        if (b >= 0) { protocol_byte(&usb_link, (uint8_t)b, now); continue; }
        spi_poll(now);
        protocol_poll(now);

        // The supply is only checked when nothing is being captured
        if ((int32_t)(now - next_vin) >= 0) {
            next_vin = now + 250;
            read_vin();
            if (!running && vin_mv > VIN_ON_MV) board_start();
            else if (running && vin_mv < VIN_OFF_MV) board_stop();
        }
        // Steady light = sampling. Slow blink = no 9 V or a fault (the ADC is off then).
        gpio_put(PIN_LED, running || (now / 500 & 1));
    }
}
