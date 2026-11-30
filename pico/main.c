// main.c - tiny_nfc stage P firmware for the Raspberry Pi Pico 2 W (RP2350, clk_sys 150 MHz)
//
//   core1 : the TAG  - polls the nfc_tag_rx FIFO, runs the C port of the chip's digital core
//                      (nfc_tag_core.c), queues the reply for nfc_tag_tx before the FDT point
//   core0 : USB-CDC command line + the READER (nfc_reader.pio fed by two endless DMA rings)
//
// Sub-stages (see docs/EMULATION.md section 0):
//   P1 loopback  : jumpers GP10 -> GP2 (carrier) and GP4 -> GP13 (LM).  host.py p1
//   P2 RF tag    : analog board: comparator -> GP2, GP4 -> Q1 / GP5 -> Q2.   host.py monitor
//   P3 silicon   : GP11 -> TT clk, GP12 -> ui[1], ui[0] = 1, TT uo[0] -> GP13.  host.py p3
//
// Pins
//   GP2  in   tag carrier input (13.56 MHz square wave)        GP10 out reader gated carrier
//   GP3  out  tag PAUSE (missing-pulse detector, = uo[2])       GP11 out reader free-running clock
//   GP4  out  tag LM, external switch Q1 (lm=ext, default)      GP12 out reader pause level
//   GP5  out  tag LM, on-chip-like switch Q2 (lm=onchip)        GP13 in  reader LM sense
//   GP6  out  RX_OK toggle (= uo[3])   GP7 out RX_BAD toggle (= uo[4])
//
// SPDX-License-Identifier: Apache-2.0
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/multicore.h"
#include "hardware/pio.h"
#include "hardware/dma.h"
#include "hardware/clocks.h"
#include "hardware/sync.h"
#include "hardware/timer.h"

#include "nfc_tag_core.h"
#include "nfc_reader_codec.h"
#include "rc522.h"
#include "nfc_tag.pio.h"
#include "nfc_reader.pio.h"

#define FW_VERSION "1.1a"

#define PIN_CARRIER   2
#define PIN_PAUSE     3
#define PIN_LM_EXT    4
#define PIN_LM_ONCHIP 5
#define PIN_RX_OK     6
#define PIN_RX_BAD    7
#define PIN_RD_BASE   10   /* 10 gated carrier, 11 clock, 12 pause */
#define PIN_RD_SENSE  13

#define SM_RX 0            /* PIO0 */
#define SM_TX 1            /* PIO0 */
#define SM_RD 0            /* PIO1 */

// ------------------------------------------------------------------ timing constants (verified in sim/)
#define N_FDT_DEFAULT 1170 /* FDT point = N+1 carrier edges after the pause end -> 1172/fc (1236 with pad) */
#define EOF_US        25   /* no pause for 25 us (> 256/fc) = end of frame (RTL: cnt == 300) */
#define GUARD_US      78   /* a reply not queued by then would miss the 86 us FDT: drop it */

// ------------------------------------------------------------------ configuration (core0 writes, core1 applies)
typedef struct {
    int mpd;               // missing-pulse detector timeout, polls of 13.3 ns (1..31)
    int fdt_adj;           // added to N_FDT_DEFAULT (carrier cycles)
    int lm_pin;            // PIN_LM_EXT or PIN_LM_ONCHIP
    int uid_cfg, rw_pages, cc3;
    int pause_len;         // reader pause length in carrier cycles (28..41)
    bool reader_on;
    bool lm_off;           // 1.1: decode and log only, never load-modulate (S2/S3, sniffing)
} cfg_t;

static cfg_t cfg = {16, 0, PIN_LM_EXT, 5, 12, 0x00, 34, true, false};   // 1.1: RW_PAGES 12 as the 2x2 chip
static volatile bool cfg_req, cfg_ack, reset_req, mem_req;
static volatile uint8_t mem_copy[64];
static volatile uint8_t tag_state_copy;
static volatile uint32_t stat_copy[9];

// ------------------------------------------------------------------ frame log (core1 -> core0)
typedef struct {
    uint32_t t_us;
    uint8_t  nb, bpos, ok, bad, state, kind, late;
    uint8_t  bytes[9];
    uint16_t nslots;
} flog_t;
#define LOG_N 256
static flog_t flog[LOG_N];
static volatile uint32_t log_head, log_tail;

// ------------------------------------------------------------------ PIO handles
static uint off_rx, off_tx, off_rd;
static int dma_tx = -1, dma_rx = -1;
#define RING_W 4096u                                  /* 16 KB per ring = 9.6 ms of carrier */
static uint32_t tx_ring[RING_W] __attribute__((aligned(RING_W * 4)));
static uint32_t rx_ring[RING_W] __attribute__((aligned(RING_W * 4)));

// ================================================================== TAG (core1)
static nfc_tag_t tag;
static tag_slotgen_t tx_gen;                          // 1.1: reply streamed word by word
static int tx_left;                                   // words of the queued reply not yet in the FIFO
static uint32_t n_fdt, n_late, n_abort, n_quiet;

static void tag_pio_config(void) {
    PIO pio = pio0;
    pio_sm_set_enabled(pio, SM_RX, false);
    pio_sm_set_enabled(pio, SM_TX, false);
    // MPD timeout: patch the two "set y, N" instructions
    pio->instr_mem[off_rx + nfc_tag_rx_offset_cycle]  = pio_encode_set(pio_y, (uint)cfg.mpd);
    pio->instr_mem[off_rx + nfc_tag_rx_offset_hi_arm] = pio_encode_set(pio_y, (uint)cfg.mpd);

    // ---- nfc_tag_rx
    pio_sm_config c = nfc_tag_rx_program_get_default_config(off_rx);
    sm_config_set_in_pins(&c, PIN_CARRIER);
    sm_config_set_jmp_pin(&c, PIN_CARRIER);
    sm_config_set_set_pins(&c, PIN_PAUSE, 1);
    sm_config_set_clkdiv_int_frac(&c, 1, 0);
    pio_sm_init(pio, SM_RX, off_rx, &c);
    pio_sm_set_consecutive_pindirs(pio, SM_RX, PIN_PAUSE, 1, true);
    n_fdt = (uint32_t)(N_FDT_DEFAULT + cfg.fdt_adj);
    pio_sm_put(pio, SM_RX, n_fdt);
    pio_sm_exec(pio, SM_RX, pio_encode_pull(false, true));
    pio_sm_exec(pio, SM_RX, pio_encode_mov(pio_x, pio_osr));
    pio_sm_exec(pio, SM_RX, pio_encode_set(pio_pins, 0));

    // ---- nfc_tag_tx
    gpio_put(PIN_LM_EXT, 0);
    gpio_put(PIN_LM_ONCHIP, 0);
    gpio_set_function(PIN_LM_EXT, GPIO_FUNC_SIO);      // the unused LM pin stays a low SIO output
    gpio_set_function(PIN_LM_ONCHIP, GPIO_FUNC_SIO);
    if (!cfg.lm_off) pio_gpio_init(pio, (uint)cfg.lm_pin);   // lm=off: both LM pins stay low SIO outputs
    c = nfc_tag_tx_program_get_default_config(off_tx);
    sm_config_set_in_pins(&c, PIN_CARRIER);
    sm_config_set_out_pins(&c, (uint)cfg.lm_pin, 1);
    sm_config_set_set_pins(&c, (uint)cfg.lm_pin, 1);
    sm_config_set_out_shift(&c, true, false, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);
    sm_config_set_clkdiv_int_frac(&c, 1, 0);
    pio_sm_init(pio, SM_TX, off_tx, &c);
    pio_sm_set_consecutive_pindirs(pio, SM_TX, (uint)cfg.lm_pin, 1, true);
    pio_sm_exec(pio, SM_TX, pio_encode_set(pio_pins, 0));
    pio_sm_exec(pio, SM_TX, pio_encode_set(pio_x, 0));
    pio_interrupt_clear(pio, 1);
    pio_set_sm_mask_enabled(pio, (1u << SM_RX) | (1u << SM_TX), true);
}

static void __not_in_flash_func(tx_abort)(void) {
    PIO pio = pio0;
    pio_sm_set_enabled(pio, SM_TX, false);
    pio_sm_clear_fifos(pio, SM_TX);
    pio_sm_restart(pio, SM_TX);
    pio_sm_exec(pio, SM_TX, pio_encode_set(pio_pins, 0));
    pio_sm_exec(pio, SM_TX, pio_encode_set(pio_x, 0));
    pio_sm_exec(pio, SM_TX, pio_encode_jmp(off_tx));
    pio_interrupt_clear(pio, 1);
    pio_sm_set_enabled(pio, SM_TX, true);
    tx_left = 0;
    n_abort++;
}

static inline bool tx_busy(void) {
    return tx_left > 0 || !pio_sm_is_tx_fifo_empty(pio0, SM_TX) || pio_sm_get_pc(pio0, SM_TX) != off_tx;
}

static void __not_in_flash_func(log_frame)(uint32_t t, int nslots, bool late) {
    uint32_t h = log_head;
    if (h - log_tail >= LOG_N) return;                 // log full: core0 not reading, drop
    flog_t *e = &flog[h % LOG_N];
    e->t_us = t; e->nb = tag.last_nb; e->bpos = tag.last_bpos; e->ok = tag.last_ok; e->bad = tag.last_bad;
    e->state = tag.state; e->kind = nslots ? tag.kind : K_NONE; e->late = late; e->nslots = (uint16_t)nslots;
    memcpy(e->bytes, tag.last_rx, 9);
    __dmb();
    log_head = h + 1;
}

// ------------------------------------------------------------------ EOF timing instrumentation (1.0a)
// det  = time from the last pause end to the start of tag_rx_eof (EOF detection: EOF_US + loop)
// proc = time spent in tag_rx_eof (decode + reply build).  A reply is dropped as late when
// det + proc >= GUARD_US.  Microsecond resolution (timer_hw->timerawl).
static volatile uint32_t tm_n[K_NONE + 1], tm_det_last[K_NONE + 1], tm_det_max[K_NONE + 1],
                         tm_proc_last[K_NONE + 1], tm_proc_max[K_NONE + 1];
static volatile bool tm_clear;
static void __not_in_flash_func(tm_record)(int k, uint32_t det, uint32_t proc) {
    if (tm_clear) {
        for (int i = 0; i <= K_NONE; i++) tm_n[i] = tm_det_last[i] = tm_det_max[i] = tm_proc_last[i] = tm_proc_max[i] = 0;
        tm_clear = false;
    }
    if (k < 0 || k > K_NONE) k = K_NONE;
    tm_n[k]++;
    tm_det_last[k] = det;   if (det > tm_det_max[k]) tm_det_max[k] = det;
    tm_proc_last[k] = proc; if (proc > tm_proc_max[k]) tm_proc_max[k] = proc;
}

static void __not_in_flash_func(core1_main)(void) {
    bool frame_open = false;
    uint32_t t_last = 0;
    for (;;) {
        if (cfg_req) {                                // apply configuration / reset between frames
            tag_pio_config();
            tag_init(&tag, (uint8_t)cfg.uid_cfg, (uint8_t)cfg.rw_pages, (uint8_t)cfg.cc3);
            tx_left = 0; frame_open = false;
            cfg_req = false; cfg_ack = true;
        }
        if (reset_req) {
            tag_init(&tag, (uint8_t)cfg.uid_cfg, (uint8_t)cfg.rw_pages, (uint8_t)cfg.cc3);
            reset_req = false;
        }
        if (mem_req) {
            for (int a = 0; a < 64; a++) mem_copy[a] = tag_mem_byte(&tag, (uint8_t)a);
            tag_state_copy = tag.state;
            stat_copy[0] = tag.n_sof; stat_copy[1] = tag.n_eof; stat_copy[2] = tag.n_ok;
            stat_copy[3] = tag.n_bad; stat_copy[4] = tag.n_ferr; stat_copy[5] = tag.n_reply;
            stat_copy[6] = n_late; stat_copy[7] = n_abort; stat_copy[8] = n_quiet;
            mem_req = false;
        }
        if (!pio_sm_is_rx_fifo_empty(pio0, SM_RX)) {
            uint32_t x = pio0->rxf[SM_RX];
            t_last = timer_hw->timerawl;
            if (tag_rx_interval(&tag, n_fdt - x) && tx_busy()) tx_abort();
            frame_open = true;
            continue;
        }
        uint32_t now = timer_hw->timerawl;
        if (frame_open && now - t_last > EOF_US) {
            frame_open = false;
            uint32_t okb = tag.n_ok, badb = tag.n_bad;
            uint32_t t0 = timer_hw->timerawl;
            int n = tag_rx_eof_begin(&tag, &tx_gen, TAG_MAX_SLOT_WORDS);   // decode + reply set-up only
            bool late = false;
            if (n) {
                if (cfg.lm_off) { n_quiet++; }
                else if (timer_hw->timerawl - t_last < GUARD_US) {
                    tx_left = tx_gen.words;                  // queue now; the rest follows below and
                    while (tx_left && !pio_sm_is_tx_fifo_full(pio0, SM_TX)) {   // while it is sent
                        pio0->txf[SM_TX] = tag_slots_next(&tx_gen);
                        tx_left--;
                    }
                } else { late = true; n_late++; }
            }
            uint32_t t1 = timer_hw->timerawl;                // proc = decode + set-up + first FIFO fill
            tm_record(n ? tag.kind : K_NONE, t0 - t_last, t1 - t0);
            if (tag.n_ok != okb) gpio_xor_mask(1u << PIN_RX_OK);
            if (tag.n_bad != badb) gpio_xor_mask(1u << PIN_RX_BAD);
            log_frame(t_last, late ? 0 : n, late);
        }
        while (tx_left && !pio_sm_is_tx_fifo_full(pio0, SM_TX)) {   // 1 word per 18.9 us drains
            pio0->txf[SM_TX] = tag_slots_next(&tx_gen);
            tx_left--;
        }
    }
}

// ================================================================== READER (core0)
static void reader_init(void) {
    PIO pio = pio1;
    for (int p = PIN_RD_BASE; p < PIN_RD_BASE + 3; p++) pio_gpio_init(pio, (uint)p);
    pio_sm_config c = nfc_reader_program_get_default_config(off_rd);
    sm_config_set_set_pins(&c, PIN_RD_BASE, 3);
    sm_config_set_in_pins(&c, PIN_RD_SENSE);
    sm_config_set_out_shift(&c, true, true, 32);       // TX bits LSB first, autopull
    sm_config_set_in_shift(&c, true, true, 32);        // samples LSB first, autopush
    sm_config_set_clkdiv_int_frac(&c, 1, 0);
    pio_sm_init(pio, SM_RD, off_rd, &c);
    pio_sm_set_consecutive_pindirs(pio, SM_RD, PIN_RD_BASE, 3, true);
    // make the OSR deterministically empty so TX word k and RX word k cover the same 32 periods
    pio_sm_put(pio, SM_RD, 0xFFFFFFFFu);
    pio_sm_exec(pio, SM_RD, pio_encode_pull(false, true));
    pio_sm_exec(pio, SM_RD, pio_encode_out(pio_null, 32));
    pio_sm_exec(pio, SM_RD, pio_encode_mov(pio_isr, pio_null));

    for (uint i = 0; i < RING_W; i++) { tx_ring[i] = 0xFFFFFFFFu; rx_ring[i] = 0; }
    if (dma_tx < 0) { dma_tx = dma_claim_unused_channel(true); dma_rx = dma_claim_unused_channel(true); }
    const uint32_t endless = (uint32_t)DMA_CH0_TRANS_COUNT_MODE_VALUE_ENDLESS << DMA_CH0_TRANS_COUNT_MODE_LSB;

    dma_channel_config d = dma_channel_get_default_config((uint)dma_rx);
    channel_config_set_transfer_data_size(&d, DMA_SIZE_32);
    channel_config_set_read_increment(&d, false);
    channel_config_set_write_increment(&d, true);
    channel_config_set_ring(&d, true, 14);             // 16 KB write ring
    channel_config_set_dreq(&d, pio_get_dreq(pio, SM_RD, false));
    dma_channel_configure((uint)dma_rx, &d, rx_ring, &pio->rxf[SM_RD], endless | 1u, true);

    d = dma_channel_get_default_config((uint)dma_tx);
    channel_config_set_transfer_data_size(&d, DMA_SIZE_32);
    channel_config_set_read_increment(&d, true);
    channel_config_set_write_increment(&d, false);
    channel_config_set_ring(&d, false, 14);            // 16 KB read ring
    channel_config_set_dreq(&d, pio_get_dreq(pio, SM_RD, true));
    dma_channel_configure((uint)dma_tx, &d, &pio->txf[SM_RD], tx_ring, endless | 1u, true);

    while (!pio_sm_is_tx_fifo_full(pio, SM_RD)) tight_loop_contents();
    pio_sm_set_enabled(pio, SM_RD, true);
}

static void reader_stop(void) {
    pio_sm_set_enabled(pio1, SM_RD, false);
    dma_channel_abort((uint)dma_tx);
    dma_channel_abort((uint)dma_rx);
    pio_sm_clear_fifos(pio1, SM_RD);
    pio_sm_exec(pio1, SM_RD, pio_encode_set(pio_pins, 0));
}

static inline uint32_t ring_idx(int ch, bool rd, const uint32_t *ring) {
    uintptr_t a = rd ? dma_hw->ch[ch].read_addr : dma_hw->ch[ch].write_addr;
    return (uint32_t)((a - (uintptr_t)ring) / 4u) & (RING_W - 1u);
}

static uint32_t smp_buf[1400];                       /* >= (160 + 3) * 128 + 1236 + 165 * 128 + 512 periods */

// One reader transaction.  Returns number of response bits (after SOF), -1 no answer, <-1 error.
static int reader_txrx(const uint8_t *bits, int nbits, uint8_t *out, int max_out, int *fdt) {
    if (!cfg.reader_on) return -10;
    uint16_t starts[RD_MAX_PAUSES];
    int total, last_end;
    int np = rd_pauses(bits, nbits, cfg.pause_len, starts, RD_MAX_PAUSES, &total, &last_end);
    int nper = total + 1236 + 165 * 128 + 512;
    uint32_t nw = (uint32_t)(nper + 31) / 32u;
    if (nw > sizeof smp_buf / 4) return -11;

    uint32_t irq = save_and_disable_interrupts();
    uint32_t s = (ring_idx(dma_tx, true, tx_ring) + 64u) & (RING_W - 1u);   // ~150 us ahead of the SM
    rd_apply_pauses(tx_ring, RING_W, s * 32u, starts, np, cfg.pause_len, 0);
    restore_interrupts(irq);

    absolute_time_t to = make_timeout_time_ms(30);
    for (;;) {
        uint32_t w = ring_idx(dma_rx, false, rx_ring);
        int d = (int)((w - s + RING_W / 2u) & (RING_W - 1u)) - (int)(RING_W / 2u);
        if (d > (int)nw) break;
        if (time_reached(to)) { rd_apply_pauses(tx_ring, RING_W, s * 32u, starts, np, cfg.pause_len, 1); return -12; }
    }
    for (uint32_t i = 0; i < nw; i++) smp_buf[i] = rx_ring[(s + i) & (RING_W - 1u)];
    rd_apply_pauses(tx_ring, RING_W, s * 32u, starts, np, cfg.pause_len, 1);
    return rd_decode(smp_buf, nper, last_end, out, max_out, fdt);
}

// ================================================================== USB command line (core0)
static const char *kind_name(int k) {
    static const char *n[] = {"ATQA", "ACOL", "SAK", "READ", "ACK", "NAK", "-"};
    return (k >= 0 && k <= K_NONE) ? n[k] : "?";
}

static void wait_core1_cfg(void) {
    cfg_ack = false; cfg_req = true;
    absolute_time_t to = make_timeout_time_ms(100);
    while (!cfg_ack && !time_reached(to)) tight_loop_contents();
}

static void snapshot(void) {
    mem_req = true;
    absolute_time_t to = make_timeout_time_ms(100);
    while (mem_req && !time_reached(to)) tight_loop_contents();
}

static void print_cfg(void) {
    printf("cfg mpd=%d fdt=%d lm=%s uid=%d rw=%d cc=%s pl=%d reader=%s nfdt=%lu clk=%lu\n",
           cfg.mpd, cfg.fdt_adj, cfg.lm_off ? "off" : cfg.lm_pin == PIN_LM_EXT ? "ext" : "onchip", cfg.uid_cfg, cfg.rw_pages,
           cfg.cc3 ? "ro" : "rw", cfg.pause_len, cfg.reader_on ? "on" : "off",
           (unsigned long)(N_FDT_DEFAULT + cfg.fdt_adj), (unsigned long)clock_get_hz(clk_sys));
}

static void cmd_cfg(char *args) {
    bool tag_change = false;
    for (char *tok = strtok(args, " "); tok; tok = strtok(NULL, " ")) {
        char *eq = strchr(tok, '=');
        if (!eq) { printf("err bad token %s\n", tok); return; }
        *eq = 0;
        const char *k = tok, *v = eq + 1;
        if (!strcmp(k, "mpd")) { int n = atoi(v); if (n < 1 || n > 31) { printf("err mpd 1..31\n"); return; } cfg.mpd = n; tag_change = true; }
        else if (!strcmp(k, "fdt")) { cfg.fdt_adj = atoi(v); tag_change = true; }
        else if (!strcmp(k, "lm")) {
            if (strcmp(v, "ext") && strcmp(v, "onchip") && strcmp(v, "off")) { printf("err lm ext|onchip|off\n"); return; }
            cfg.lm_off = !strcmp(v, "off");
            cfg.lm_pin = strcmp(v, "onchip") ? PIN_LM_EXT : PIN_LM_ONCHIP;
            tag_change = true;
        }
        else if (!strcmp(k, "uid")) { cfg.uid_cfg = atoi(v) & 15; tag_change = true; }
        else if (!strcmp(k, "rw")) { int n = atoi(v); if (n < 0 || n > 12) { printf("err rw 0..12\n"); return; } cfg.rw_pages = n; tag_change = true; }
        else if (!strcmp(k, "cc")) { cfg.cc3 = strcmp(v, "ro") ? 0x00 : 0x0F; tag_change = true; }
        else if (!strcmp(k, "pl")) { int n = atoi(v); if (n < 8 || n > 60) { printf("err pl 8..60\n"); return; } cfg.pause_len = n; }
        else if (!strcmp(k, "reader")) {
            bool on = !strcmp(v, "on");
            if (on && !cfg.reader_on) reader_init();
            if (!on && cfg.reader_on) reader_stop();
            cfg.reader_on = on;
        } else { printf("err unknown key %s\n", k); return; }
    }
    if (tag_change) wait_core1_cfg();
    print_cfg();
}

static void cmd_txrx(const char *bitstr) {
    static uint8_t bits[RD_MAX_PAUSES], out[400];
    int n = 0;
    for (const char *p = bitstr; *p && n < (int)sizeof bits; p++)
        if (*p == '0' || *p == '1') bits[n++] = (uint8_t)(*p - '0');
    if (n == 0) { printf("err no bits\n"); return; }
    int fdt = 0;
    int r = reader_txrx(bits, n, out, (int)sizeof out, &fdt);
    if (r == -1) { printf("r none\n"); return; }
    if (r < 0) { printf("r err %d\n", r); return; }
    printf("r %d %d ", fdt, r);
    for (int i = 0; i < r; i++) putchar('0' + out[i]);
    putchar('\n');
}

static void cmd_log(void) {
    int cnt = 0;
    while (log_tail != log_head && cnt < 64) {
        flog_t *e = &flog[log_tail % LOG_N];
        printf("l %lu %u %u %u %u %u %s %u %u ", (unsigned long)e->t_us, e->nb, e->bpos, e->ok, e->bad,
               e->state, kind_name(e->kind), e->nslots, e->late);
        int nby = e->nb ? (e->nb < 7 ? e->nb : 7) : 1;    /* first 7 bytes are kept (CRC of long frames not) */
        for (int i = 0; i < nby; i++) printf("%02X", e->bytes[i]);
        putchar('\n');
        __dmb();
        log_tail++;
        cnt++;
    }
    printf("l end\n");
}

static void handle(char *line) {
    while (*line == ' ') line++;
    if (!*line) return;
    char *arg = strchr(line, ' ');
    if (arg) *arg++ = 0; else arg = line + strlen(line);
    if (!strcmp(line, "ping")) printf("pong tiny_nfc_pico %s\n", FW_VERSION);
    else if (!strcmp(line, "t")) cmd_txrx(arg);
    else if (!strcmp(line, "reset")) { reset_req = true; while (reset_req) tight_loop_contents(); printf("ok reset\n"); }
    else if (!strcmp(line, "cfg")) { if (*arg) cmd_cfg(arg); else print_cfg(); }
    else if (!strcmp(line, "tag")) {
        snapshot();
        printf("tag state=%u sof=%lu eof=%lu ok=%lu bad=%lu ferr=%lu reply=%lu late=%lu abort=%lu quiet=%lu\n",
               tag_state_copy, (unsigned long)stat_copy[0], (unsigned long)stat_copy[1], (unsigned long)stat_copy[2],
               (unsigned long)stat_copy[3], (unsigned long)stat_copy[4], (unsigned long)stat_copy[5],
               (unsigned long)stat_copy[6], (unsigned long)stat_copy[7], (unsigned long)stat_copy[8]);
    } else if (!strcmp(line, "mem")) {
        snapshot();
        printf("mem ");
        for (int a = 0; a < 64; a++) printf("%02X", mem_copy[a]);
        putchar('\n');
    } else if (!strcmp(line, "log")) cmd_log();
    else if (!strcmp(line, "tm") && !strcmp(arg, "reset")) { tm_clear = true; printf("ok tm reset\n"); }
    else if (!strcmp(line, "tm")) {
        // per reply kind: frames, EOF detection delay and EOF processing time (last / max, us);
        // 1.1: proc = decode + reply set-up + first FIFO fill (the rest is streamed while sending)
        for (int k = 0; k <= K_NONE; k++) {
            if (!tm_n[k]) continue;
            printf("tm %-4s n=%lu det=%lu/%lu proc=%lu/%lu total_max=%lu guard=%d\n", kind_name(k),
                   (unsigned long)tm_n[k], (unsigned long)tm_det_last[k], (unsigned long)tm_det_max[k],
                   (unsigned long)tm_proc_last[k], (unsigned long)tm_proc_max[k],
                   (unsigned long)(tm_det_max[k] + tm_proc_max[k]), GUARD_US);
        }
        printf("tm end\n");
    }
    else if (!strcmp(line, "rd")) rc522_cmd(arg);
    else if (!strcmp(line, "help"))
        printf("cmds: ping | cfg [mpd=1..31 fdt=+-n lm=ext|onchip|off uid=0..15 rw=0..12 cc=rw|ro pl=28..41 reader=on|off]"
               " | reset | t <bits> | tag | mem | log | tm [reset] | rd <init [kHz]|spitest [n]|on|off|reqa|wupa|id|read p|write p hex8|"
               "dump [n]|halt|poll n [ms]|raw hex [bits]|rawc hex|reg a [v]|cfg modwidth= gain= drive=>\n");
    else printf("err unknown command %s\n", line);
}

int main(void) {
    if (clock_get_hz(clk_sys) != 150000000u) set_sys_clock_khz(150000, true);
    stdio_init_all();

    // GPIO: no pulls on inputs (RP2350-E9), debug outputs low
    const uint ins[] = {PIN_CARRIER, PIN_RD_SENSE};
    for (int i = 0; i < 2; i++) { gpio_init(ins[i]); gpio_disable_pulls(ins[i]); }
    gpio_set_function(PIN_CARRIER, GPIO_FUNC_PIO0);
    gpio_set_function(PIN_RD_SENSE, GPIO_FUNC_PIO1);
    pio_gpio_init(pio0, PIN_PAUSE);
    const uint outs[] = {PIN_LM_EXT, PIN_LM_ONCHIP, PIN_RX_OK, PIN_RX_BAD};
    for (int i = 0; i < 4; i++) { gpio_init(outs[i]); gpio_set_dir(outs[i], true); gpio_put(outs[i], 0); }

    off_rx = (uint)pio_add_program(pio0, &nfc_tag_rx_program);
    off_tx = (uint)pio_add_program(pio0, &nfc_tag_tx_program);
    off_rd = (uint)pio_add_program(pio1, &nfc_reader_program);

    tag_init(&tag, (uint8_t)cfg.uid_cfg, (uint8_t)cfg.rw_pages, (uint8_t)cfg.cc3);
    tag_pio_config();
    reader_init();
    multicore_launch_core1(core1_main);

    static char line[1024];
    int n = 0;
    for (;;) {
        int ch = getchar_timeout_us(100000);
        if (ch == PICO_ERROR_TIMEOUT) continue;
        if (ch == '\r' || ch == '\n') { line[n] = 0; handle(line); n = 0; fflush(stdout); }
        else if (n < (int)sizeof line - 1) line[n++] = (char)ch;
    }
}
