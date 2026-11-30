// rc522.c - NXP MFRC522 reader driver + "rd" command set (firmware 1.1, core 0)
// Register map and command sequence follow the NXP MFRC522 data sheet; the init values are the
// usual ones (timer 25 ms timeout, Force100ASK, CRC preset 6363h). CRC_A and parity of ISO 14443A
// frames: parity by the chip, CRC_A computed here (TxCRCEn / RxCRCEn stay off) so short frames,
// bit-oriented anticollision and 4-bit ACK/NAK all go through one transceive path.
// SPDX-License-Identifier: Apache-2.0
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pico/stdlib.h"
#include "hardware/spi.h"
#include "rc522.h"

#define RC_SPI      spi0
#define PIN_RC_MISO 16
#define PIN_RC_CS   17
#define PIN_RC_SCK  18
#define PIN_RC_MOSI 19
#define PIN_RC_RST  20
#define PIN_RC_SYNC 22                             // 1.1b: scope sync, high from StartSend to end of exchange
#define RC_SPI_HZ   4000000u                       // default; 'rd init <kHz>' overrides
// MFRC522 SPI timing: NSS must stay high between two transfers and must not change right next to an
// SCK edge. At 150 MHz two gpio_put() calls are ~7 ns apart, so back-to-back accesses (init, transceive)
// were merged by the chip (1.1: wrong reads such as VersionReg EE, ErrorReg 8C on every REQA).
// 1.1a: >= 1 us NSS high between transfers and >= 200 ns set-up / hold around them.
#define RC_CS_SETUP_CYC 30u                        // 200 ns at 150 MHz
#define RC_CS_GAP_US    1u

enum {                                     // registers
    CommandReg = 0x01, ComIEnReg = 0x02, ComIrqReg = 0x04, DivIrqReg = 0x05, ErrorReg = 0x06,
    Status2Reg = 0x08, FIFODataReg = 0x09, FIFOLevelReg = 0x0A, ControlReg = 0x0C, BitFramingReg = 0x0D,
    CollReg = 0x0E, ModeReg = 0x11, TxModeReg = 0x12, RxModeReg = 0x13, TxControlReg = 0x14,
    TxASKReg = 0x15, ModWidthReg = 0x24, RFCfgReg = 0x26, CWGsPReg = 0x28, ModGsPReg = 0x29,
    TModeReg = 0x2A, TPrescalerReg = 0x2B, TReloadRegH = 0x2C, TReloadRegL = 0x2D, VersionReg = 0x37,
};
enum { PCD_Idle = 0x00, PCD_Transceive = 0x0C, PCD_SoftReset = 0x0F };
enum { ST_OK = 0, ST_TIMEOUT = 1, ST_ERR = 2, ST_COLL = 3, ST_CRC = 4, ST_NOINIT = 5 };
static const char *st_name[] = {"ok", "timeout", "err", "coll", "crc", "noinit"};

static bool rc_ready;
static uint32_t rc_hz = RC_SPI_HZ;
static uint8_t rc_err;                     // ErrorReg of the last failed transceive

// ------------------------------------------------------------------ SPI register access
static inline void cs_lo(void) { gpio_put(PIN_RC_CS, 0); busy_wait_at_least_cycles(RC_CS_SETUP_CYC); }
static inline void cs_hi(void) {
    busy_wait_at_least_cycles(RC_CS_SETUP_CYC);
    gpio_put(PIN_RC_CS, 1);
    busy_wait_us_32(RC_CS_GAP_US);
}
static void wr(uint8_t reg, uint8_t v) {
    uint8_t b[2] = {(uint8_t)((reg << 1) & 0x7E), v};
    cs_lo(); spi_write_blocking(RC_SPI, b, 2); cs_hi();
}
static uint8_t rd(uint8_t reg) {
    uint8_t t[2] = {(uint8_t)(0x80 | ((reg << 1) & 0x7E)), 0}, r[2];
    cs_lo(); spi_write_read_blocking(RC_SPI, t, r, 2); cs_hi();
    return r[1];
}
static void setb(uint8_t reg, uint8_t m) { wr(reg, (uint8_t)(rd(reg) | m)); }
static void clrb(uint8_t reg, uint8_t m) { wr(reg, (uint8_t)(rd(reg) & ~m)); }

// ------------------------------------------------------------------ ISO 14443A helpers
static uint16_t crc_a(const uint8_t *d, int n) {
    uint16_t c = 0x6363;
    for (int i = 0; i < n; i++) {
        uint8_t v = d[i] ^ (uint8_t)c;
        v ^= (uint8_t)(v << 4);
        c = (uint16_t)((c >> 8) ^ ((uint16_t)v << 8) ^ ((uint16_t)v << 3) ^ (v >> 4));
    }
    return c;
}
static int add_crc(uint8_t *d, int n) { uint16_t c = crc_a(d, n); d[n] = (uint8_t)c; d[n + 1] = (uint8_t)(c >> 8); return n + 2; }
static bool crc_good(const uint8_t *d, int n) { return n >= 3 && crc_a(d, n - 2) == (uint16_t)(d[n - 2] | (d[n - 1] << 8)); }

static void hexline(const uint8_t *d, int n) { for (int i = 0; i < n; i++) printf("%02X", d[i]); }
static int parse_hex(const char *s, uint8_t *out, int max) {
    int n = 0, hi = -1;
    for (; *s && n < max; s++) {
        int v = (*s >= '0' && *s <= '9') ? *s - '0' : (*s >= 'a' && *s <= 'f') ? *s - 'a' + 10
              : (*s >= 'A' && *s <= 'F') ? *s - 'A' + 10 : -1;
        if (v < 0) { if (*s == ' ') continue; break; }
        if (hi < 0) hi = v; else { out[n++] = (uint8_t)(hi << 4 | v); hi = -1; }
    }
    return n;
}

// ------------------------------------------------------------------ init and transceive
static int rc_init(void) {
    rc_hz = spi_init(RC_SPI, rc_hz);                 // actual rate the divider gives
    spi_set_format(RC_SPI, 8, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);
    gpio_set_function(PIN_RC_MISO, GPIO_FUNC_SPI);
    gpio_set_function(PIN_RC_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_RC_MOSI, GPIO_FUNC_SPI);
    gpio_init(PIN_RC_CS); gpio_set_dir(PIN_RC_CS, true); gpio_put(PIN_RC_CS, 1);
    gpio_init(PIN_RC_RST); gpio_set_dir(PIN_RC_RST, true);
    gpio_init(PIN_RC_SYNC); gpio_set_dir(PIN_RC_SYNC, true); gpio_put(PIN_RC_SYNC, 0);
    gpio_put(PIN_RC_RST, 0); sleep_ms(2); gpio_put(PIN_RC_RST, 1); sleep_ms(50);   // hard reset
    wr(CommandReg, PCD_SoftReset); sleep_ms(50);
    for (int i = 0; i < 10 && (rd(CommandReg) & 0x10); i++) sleep_ms(5);          // PowerDown cleared
    wr(TxModeReg, 0x00); wr(RxModeReg, 0x00);       // 106 kbit/s, no hardware CRC
    wr(ModWidthReg, 0x26);
    wr(TModeReg, 0x80); wr(TPrescalerReg, 0xA9);    // TAuto, 40 kHz timer
    wr(TReloadRegH, 0x03); wr(TReloadRegL, 0xE8);   // 1000 ticks = 25 ms receive timeout
    wr(TxASKReg, 0x40);                             // Force100ASK: 100 % ASK pauses (ISO 14443A)
    wr(ModeReg, 0x3D);                              // CRC preset 6363h
    clrb(CollReg, 0x80);                            // bits after a collision are cleared
    setb(TxControlReg, 0x03);                       // antenna drivers TX1, TX2 on
    uint8_t v = rd(VersionReg);
    rc_ready = (v != 0x00 && v != 0xFF);
    return v;
}

// tx: bytes, txbits = number of valid bits in the last byte (0 = 8). Returns status; *rxbits = bits received.
static int rc_txrx(const uint8_t *tx, int ntx, int txlast, uint8_t *rx, int rxmax, int *rxbits, int rxalign) {
    if (!rc_ready) return ST_NOINIT;
    wr(CommandReg, PCD_Idle);
    wr(ComIrqReg, 0x7F);                            // clear all IRQ flags
    wr(FIFOLevelReg, 0x80);                         // flush FIFO
    for (int i = 0; i < ntx; i++) wr(FIFODataReg, tx[i]);
    wr(BitFramingReg, (uint8_t)((rxalign << 4) | (txlast & 7)));
    wr(CommandReg, PCD_Transceive);
    uint8_t bf = rd(BitFramingReg);
    gpio_put(PIN_RC_SYNC, 1);                       // scope sync: RF frame starts ~1 SPI write after this edge
    wr(BitFramingReg, (uint8_t)(bf | 0x80));        // StartSend
    absolute_time_t to = make_timeout_time_ms(40);
    uint8_t irq;
    for (;;) {
        irq = rd(ComIrqReg);
        if (irq & 0x30) break;                      // RxIRq or IdleIRq
        if ((irq & 0x01) || time_reached(to)) {
            gpio_put(PIN_RC_SYNC, 0);
            clrb(BitFramingReg, 0x80); wr(CommandReg, PCD_Idle); return ST_TIMEOUT;
        }
    }
    gpio_put(PIN_RC_SYNC, 0);
    clrb(BitFramingReg, 0x80);
    uint8_t err = rd(ErrorReg);
    if (err & 0x13) { rc_err = err; return ST_ERR; }        // BufferOvfl, ParityErr, ProtocolErr
    int n = rd(FIFOLevelReg);
    if (n > rxmax) n = rxmax;
    for (int i = 0; i < n; i++) rx[i] = rd(FIFODataReg);
    int last = rd(ControlReg) & 0x07;
    *rxbits = n ? (n - 1) * 8 + (last ? last : 8) : 0;
    if (err & 0x08) { rc_err = err; return ST_COLL; }
    return n ? ST_OK : ST_TIMEOUT;
}

static int rc_short(uint8_t cmd7, uint8_t *atqa) {          // REQA 26h / WUPA 52h, 7-bit frame
    int nb = 0;
    wr(BitFramingReg, 0x00);
    int st = rc_txrx(&cmd7, 1, 7, atqa, 2, &nb, 0);
    if (st == ST_OK && nb != 16) st = ST_ERR;
    return st;
}

static int rc_frame_crc(const uint8_t *d, int n, uint8_t *rx, int rxmax, int *nrx) {   // std frame + CRC_A
    uint8_t f[24]; memcpy(f, d, (size_t)n); n = add_crc(f, n);
    int nb = 0, st = rc_txrx(f, n, 0, rx, rxmax, &nb, 0);
    *nrx = nb;
    return st;
}

static uint8_t uid[7], atqa[2], sak;
static int uid_len;

// full select: REQA (or WUPA), ANTICOLL + SELECT for CL1 and, if CT = 88h, CL2
static int rc_select(bool wupa) {
    uid_len = 0;
    int st = rc_short(wupa ? 0x52 : 0x26, atqa);
    // ISO 14443-3: a tag left in READY / ACTIVE by the previous command goes back to IDLE on this
    // REQA without answering; the second one then wakes it (1.1b: retry once)
    if (st == ST_TIMEOUT) st = rc_short(wupa ? 0x52 : 0x26, atqa);
    if (st) return st;
    for (int cl = 0; cl < 2; cl++) {
        uint8_t sel = cl ? 0x95 : 0x93, ac[2] = {sel, 0x20}, r[8];
        int nb = 0;
        st = rc_txrx(ac, 2, 0, r, sizeof r, &nb, 0);
        if (st) return st;
        if (nb != 40 || (r[0] ^ r[1] ^ r[2] ^ r[3]) != r[4]) return ST_ERR;   // 4 UID bytes + BCC
        uint8_t s[7] = {sel, 0x70, r[0], r[1], r[2], r[3], r[4]}, sk[4];
        st = rc_frame_crc(s, 7, sk, sizeof sk, &nb);
        if (st) return st;
        if (nb != 24 || !crc_good(sk, 3)) return ST_CRC;
        sak = sk[0];
        if (r[0] == 0x88) { memcpy(uid + uid_len, r + 1, 3); uid_len += 3; }
        else { memcpy(uid + uid_len, r, 4); uid_len += 4; }
        if (!(sak & 0x04)) return ST_OK;                                     // UID complete
    }
    return ST_ERR;
}

static int rc_read(int page, uint8_t *d16) {
    uint8_t c[2] = {0x30, (uint8_t)page}, r[20];
    int nb = 0, st = rc_frame_crc(c, 2, r, sizeof r, &nb);
    if (st) return st;
    if (nb == 4) { d16[0] = r[0]; return ST_ERR; }                         // 4-bit NAK
    if (nb != 144 || !crc_good(r, 18)) return ST_CRC;
    memcpy(d16, r, 16);
    return ST_OK;
}

static void print_st(const char *what, int st) {
    printf("rd %s %s", what, st_name[st]);
    if (st == ST_ERR || st == ST_COLL) printf(" errreg=%02X", rc_err);
}

// ------------------------------------------------------------------ "rd" command
void rc522_cmd(char *args) {
    char *sub = strtok(args, " ");
    if (!sub) { printf("rd err usage: see help\n"); return; }
    char *a1 = strtok(NULL, " "), *a2 = strtok(NULL, " ");
    if (!strcmp(sub, "init")) {
        if (a1) { int k = atoi(a1); if (k < 100 || k > 10000) { printf("rd err init kHz 100..10000\n"); return; } rc_hz = (uint32_t)k * 1000u; }
        int v = rc_init();
        printf("rd init version=%02X spi=%lukHz %s\n", v, (unsigned long)(rc_hz / 1000u), rc_ready ? "ok" : "no-chip");
        return;
    }
    if (!rc_ready) { printf("rd noinit (run 'rd init')\n"); return; }
    if (!strcmp(sub, "spitest")) {
        // back-to-back write / read-back of two R/W registers, as fast as the driver allows: every
        // access pattern the transceive path uses. Restores the registers afterwards.
        int n = a1 ? atoi(a1) : 256, bad = 0;
        uint8_t keep_mw = rd(ModWidthReg), keep_tr = rd(TReloadRegL);
        uint8_t ver0 = rd(VersionReg);
        for (int i = 0; i < n; i++) {
            uint8_t v1 = (uint8_t)(i * 37 + 11), v2 = (uint8_t)~v1;
            wr(ModWidthReg, v1); wr(TReloadRegL, v2);
            uint8_t r1 = rd(ModWidthReg), r2 = rd(TReloadRegL), rv = rd(VersionReg);
            if (r1 != v1 || r2 != v2 || rv != ver0) bad++;
        }
        wr(ModWidthReg, keep_mw); wr(TReloadRegL, keep_tr);
        printf("rd spitest n=%d errors=%d version=%02X spi=%lukHz %s\n", n, bad, ver0,
               (unsigned long)(rc_hz / 1000u), bad ? "FAIL" : "ok");
    } else if (!strcmp(sub, "on")) { setb(TxControlReg, 0x03); printf("rd field on\n"); }
    else if (!strcmp(sub, "off")) { clrb(TxControlReg, 0x03); printf("rd field off\n"); }
    else if (!strcmp(sub, "reqa") || !strcmp(sub, "wupa")) {
        int st = rc_short(!strcmp(sub, "wupa") ? 0x52 : 0x26, atqa);
        print_st(sub, st);
        if (!st) printf(" atqa=%02X%02X", atqa[0], atqa[1]);
        putchar('\n');
    } else if (!strcmp(sub, "id")) {
        int st = rc_select(a1 && !strcmp(a1, "wupa"));
        print_st("id", st);
        if (!st) { printf(" atqa=%02X%02X uid=", atqa[0], atqa[1]); hexline(uid, uid_len); printf(" sak=%02X", sak); }
        putchar('\n');
    } else if (!strcmp(sub, "read") && a1) {
        uint8_t d[16];
        int st = rc_read(atoi(a1), d);
        print_st("read", st);
        if (!st) { printf(" p=%d ", atoi(a1)); hexline(d, 16); }
        else if (st == ST_ERR) printf(" nak=%X", d[0] & 0x0F);
        putchar('\n');
    } else if (!strcmp(sub, "write") && a1 && a2) {
        uint8_t c[6] = {0xA2, (uint8_t)atoi(a1)}, r[2];
        if (parse_hex(a2, c + 2, 4) != 4) { printf("rd err write needs 8 hex digits\n"); return; }
        int nb = 0, st = rc_frame_crc(c, 6, r, sizeof r, &nb);
        if (st) { print_st("write", st); putchar('\n'); return; }
        if (nb == 4) printf("rd write %s %X\n", (r[0] & 0x0F) == 0x0A ? "ack" : "nak", r[0] & 0x0F);
        else printf("rd write err bits=%d\n", nb);
    } else if (!strcmp(sub, "dump")) {
        int pages = a1 ? atoi(a1) : 16;
        if (pages < 4 || pages > 64) pages = 16;
        int st = rc_select(false);
        if (st) { print_st("dump", st); printf(" (select)\n"); return; }
        printf("rd dump ok uid="); hexline(uid, uid_len); printf(" sak=%02X pages=%d ", sak, pages);
        for (int p = 0; p < pages; p += 4) {
            uint8_t d[16];
            st = rc_read(p, d);
            if (st) { printf(" [read %d %s]", p, st_name[st]); break; }
            hexline(d, (pages - p) >= 4 ? 16 : (pages - p) * 4);
        }
        putchar('\n');
    } else if (!strcmp(sub, "halt")) {
        uint8_t c[2] = {0x50, 0x00}, r[4];
        int nb = 0, st = rc_frame_crc(c, 2, r, sizeof r, &nb);
        printf("rd halt %s\n", st == ST_TIMEOUT ? "ok (no answer)" : "unexpected answer");
    } else if (!strcmp(sub, "poll") && a1) {
        // 1.1b: WUPA (wakes IDLE and HALT tags) then HLTA every round, so a standard tag (which goes
        // READY -> IDLE silently on a second REQA) and tiny_nfc both count every round
        int n = atoi(a1), ms = a2 ? atoi(a2) : 50, ok = 0, none = 0, bad = 0;
        for (int i = 0; i < n; i++) {
            uint8_t q[2], h[2] = {0x50, 0x00}, r[4];
            int st = rc_short(0x52, q), nb = 0;
            if (st == ST_OK && q[0] == 0x44 && q[1] == 0x00) ok++;
            else if (st == ST_TIMEOUT) none++;
            else bad++;
            rc_frame_crc(h, 2, r, sizeof r, &nb);    // HLTA: no answer expected
            sleep_ms((uint32_t)ms);
        }
        printf("rd poll n=%d (WUPA+HLTA) atqa4400=%d none=%d other=%d\n", n, ok, none, bad);
    } else if ((!strcmp(sub, "raw") || !strcmp(sub, "rawc")) && a1) {
        uint8_t f[24], r[24];
        int n = parse_hex(a1, f, 20), last = a2 ? atoi(a2) & 7 : 0, nb = 0, st;
        if (!n) { printf("rd err raw needs hex bytes\n"); return; }
        if (!strcmp(sub, "rawc")) { n = add_crc(f, n); last = 0; }
        st = rc_txrx(f, n, last, r, sizeof r, &nb, 0);
        print_st(sub, st);
        if (!st || st == ST_COLL) { printf(" bits=%d ", nb); hexline(r, (nb + 7) / 8); if (nb >= 24 && nb % 8 == 0) printf(" crc=%s", crc_good(r, nb / 8) ? "ok" : "bad"); }
        putchar('\n');
    } else if (!strcmp(sub, "reg") && a1) {
        int reg = (int)strtol(a1, NULL, 16) & 0x3F;
        if (a2) wr((uint8_t)reg, (uint8_t)strtol(a2, NULL, 16));
        printf("rd reg %02X=%02X\n", reg, rd((uint8_t)reg));
    } else if (!strcmp(sub, "cfg")) {
        for (char *t = a1; t; t = (t == a1) ? a2 : strtok(NULL, " ")) {
            char *eq = strchr(t, '=');
            if (!eq) break;
            *eq = 0;
            int v = (int)strtol(eq + 1, NULL, 0);
            if (!strcmp(t, "modwidth")) wr(ModWidthReg, (uint8_t)v);
            else if (!strcmp(t, "gain")) wr(RFCfgReg, (uint8_t)((v & 7) << 4));
            else if (!strcmp(t, "drive")) { wr(CWGsPReg, (uint8_t)(v & 0x3F)); }
            else { printf("rd err cfg key %s\n", t); return; }
        }
        printf("rd cfg modwidth=%02X gain=%d drive=%02X modgsp=%02X txask=%02X version=%02X\n", rd(ModWidthReg),
               (rd(RFCfgReg) >> 4) & 7, rd(CWGsPReg) & 0x3F, rd(ModGsPReg) & 0x3F, rd(TxASKReg), rd(VersionReg));
    } else printf("rd err unknown '%s' (init|spitest|on|off|reqa|wupa|id|read|write|dump|halt|poll|raw|rawc|reg|cfg)\n", sub);
}
