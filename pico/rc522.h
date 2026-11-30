// rc522.h - NXP MFRC522 (RC522 module) as an ISO 14443A bench reader on the Pico 2 W (firmware 1.1)
// Wiring (SPI0, 3.3 V): SDA/SS GP17, SCK GP18, MOSI GP19, MISO GP16, RST GP20, IRQ GP21 (unused).
// Runs on core 0 only (USB command "rd ..."); core 1 (the tag) is not touched.
// SPDX-License-Identifier: Apache-2.0
#ifndef RC522_H
#define RC522_H
void rc522_cmd(char *args);   // "rd <subcommand>", prints one line starting with "rd "
#endif
