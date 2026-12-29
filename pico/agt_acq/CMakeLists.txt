cmake_minimum_required(VERSION 3.13...3.28)
set(PICO_BOARD pico2 CACHE STRING "Board type")
include(pico_sdk_import.cmake)
project(agt_acq C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(agt_acq src/main.c src/capture.c src/protocol.c src/pulse.c
    src/spi_link.c)
set_source_files_properties(src/capture.c PROPERTIES
    COMPILE_OPTIONS "-O3")
pico_generate_pio_header(agt_acq ${CMAKE_CURRENT_LIST_DIR}/src/agt_acq.pio)
target_compile_options(agt_acq PRIVATE -Wall -Wextra)
target_link_libraries(agt_acq pico_stdlib pico_multicore pico_stdio_usb
    hardware_adc hardware_dma hardware_pio hardware_pwm hardware_spi)
pico_set_program_name(agt_acq "agt_acq")
pico_set_program_version(agt_acq "0.3")
pico_enable_stdio_usb(agt_acq 1)
pico_enable_stdio_uart(agt_acq 0)
pico_add_extra_outputs(agt_acq)
