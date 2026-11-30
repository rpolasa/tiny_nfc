# tiny_nfc stage P firmware - Raspberry Pi Pico 2 W (RP2350, Arm cores)
#   mkdir build && cd build && cmake .. -DPICO_SDK_PATH=/path/to/pico-sdk && make -j
cmake_minimum_required(VERSION 3.13)

set(PICO_BOARD pico2_w CACHE STRING "Board type")
include(pico_sdk_import.cmake)

project(tiny_nfc_pico C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(tiny_nfc_pico main.c nfc_tag_core.c nfc_reader_codec.c rc522.c)
pico_generate_pio_header(tiny_nfc_pico ${CMAKE_CURRENT_LIST_DIR}/nfc_tag.pio)
pico_generate_pio_header(tiny_nfc_pico ${CMAKE_CURRENT_LIST_DIR}/nfc_reader.pio)
target_compile_options(tiny_nfc_pico PRIVATE -Wall -Wextra -O2)
target_link_libraries(tiny_nfc_pico pico_stdlib pico_multicore hardware_pio hardware_dma hardware_spi)

pico_enable_stdio_usb(tiny_nfc_pico 1)
pico_enable_stdio_uart(tiny_nfc_pico 0)
pico_set_program_name(tiny_nfc_pico "tiny_nfc_pico")
pico_set_program_version(tiny_nfc_pico "1.1a")
# whole image runs from SRAM: no XIP cache misses in the tag loop on core1
pico_set_binary_type(tiny_nfc_pico copy_to_ram)
pico_add_extra_outputs(tiny_nfc_pico)
