// nfc_tag_core.c - C port of the tiny_nfc digital core (nfc_rx.v, nfc_core.v, nfc_tx.v)
// Each block below names the RTL it mirrors; keep them in step when the Verilog changes.
// SPDX-License-Identifier: Apache-2.0
#include "nfc_tag_core.h"
#include <string.h>

#ifndef TAG_FUNC
#define TAG_FUNC(x) x               /* main.c maps this to __time_critical_func on the Pico */
#endif

// ------------------------------------------------------------------ constants (nfc_core.v)
static const uint8_t U0 = 0x00, U1 = 0x54, U2 = 0x54, U3 = 0x4E, U4 = 0x46, U5 = 0x43;
static const uint8_t DEF_DAT[23] = {
    0x03, 0x14, 0xD1, 0x01, 0x10, 0x55, 0x04,
    't', 'i', 'n', 'y', 't', 'a', 'p', 'e', 'o', 'u', 't', '.', 'c', 'o', 'm', 0xFE };

static inline uint8_t def_dat(int k) { return (k >= 0 && k < 23) ? DEF_DAT[k] : 0x00; }
static inline uint8_t u6(const nfc_tag_t *t) { return (uint8_t)(0x30 | (t->uid_cfg & 0x0F)); }
static inline uint8_t bcc0(void) { return (uint8_t)(0x88 ^ U0 ^ U1 ^ U2); }
static inline uint8_t bcc1(const nfc_tag_t *t) { return (uint8_t)(U3 ^ U4 ^ U5 ^ u6(t)); }
static inline int nrw(const nfc_tag_t *t) { return t->rw_pages ? t->rw_pages * 4 : 1; }
static inline uint16_t rom_lock(const nfc_tag_t *t) {
    return (uint16_t)~((1u << (4 + t->rw_pages)) - 1u);
}
static inline uint16_t crc_step(uint16_t c, int b) {
    return ((c ^ (uint16_t)b) & 1) ? (uint16_t)((c >> 1) ^ 0x8408) : (uint16_t)(c >> 1);
}
static inline int parity_odd(uint8_t v) {           // ~^v : 1 when v has an even number of ones
    v ^= v >> 4; v ^= v >> 2; v ^= v >> 1;
    return (~v) & 1;
}

uint8_t TAG_FUNC(tag_mem_byte)(const nfc_tag_t *t, uint8_t a) {
    a &= 63;
    switch (a >> 2) {
    case 0: { const uint8_t p[4] = {U0, U1, U2, bcc0()}; return p[a & 3]; }
    case 1: { const uint8_t p[4] = {U3, U4, U5, u6(t)}; return p[a & 3]; }
    case 2: { const uint8_t p[4] = {bcc1(t), 0x48, t->lock0, t->lock1}; return p[a & 3]; }
    case 3: { const uint8_t p[4] = {0xE1, 0x10, 0x06, t->cc3}; return p[a & 3]; }
    default:
        if (a < 16 + 4 * t->rw_pages) return t->dat[(a - 16) % nrw(t)];
        return def_dat(a - 16);
    }
}

static uint8_t cl_byte(const nfc_tag_t *t, int c2, int k) {
    switch (k) {
    case 0: return c2 ? U3 : 0x88;
    case 1: return c2 ? U4 : U0;
    case 2: return c2 ? U5 : U1;
    case 3: return c2 ? u6(t) : U2;
    default: return c2 ? bcc1(t) : bcc0();
    }
}

void tag_init(nfc_tag_t *t, uint8_t uid_cfg, uint8_t rw_pages, uint8_t cc3) {
    memset(t, 0, sizeof(*t));
    t->uid_cfg = uid_cfg & 0x0F;
    t->rw_pages = rw_pages > 12 ? 12 : rw_pages;
    t->cc3 = cc3;
    t->state = S_IDLE;
    t->kind = K_NONE;
    uint16_t rl = rom_lock(t);
    t->lock0 = (uint8_t)(rl & 0xF8);
    t->lock1 = (uint8_t)(rl >> 8);
    for (int i = 0; i < nrw(t); i++) t->dat[i] = def_dat(i);
    t->par_ok = true;
    t->rcrc = 0x6363;
}

// ------------------------------------------------------------------ deframer (nfc_core.v)
static void TAG_FUNC(deframe_reset)(nfc_tag_t *t) {
    t->nb = 0; t->bpos = 0; t->sh = 0; t->par_ok = true; t->ovf = false; t->rcrc = 0x6363;
}

static void TAG_FUNC(deframe_bit)(nfc_tag_t *t, int b) {
    t->last_one = b;                                   // nfc_rx: last_one <= committed bit
    if (t->bpos == 8) {
        if (b != parity_odd(t->sh)) t->par_ok = false;
        if (t->nb == 9) t->ovf = true;
        else { if (t->nb < 7) t->rb[t->nb] = t->sh; t->nb++; }
        t->bpos = 0;
    } else {
        t->sh = (uint8_t)((b << 7) | (t->sh >> 1));
        t->rcrc = crc_step(t->rcrc, b);
        t->bpos++;
    }
}

// ------------------------------------------------------------------ Miller decoder (nfc_rx.v)
static inline void TAG_FUNC(push1)(nfc_tag_t *t, int b) {
    if (t->have_pend) deframe_bit(t, t->pend);
    t->pend = b; t->have_pend = true;
}

int TAG_FUNC(tag_rx_interval)(nfc_tag_t *t, uint32_t cnt) {
    if (cnt > 0x7FF) cnt = 0x7FF;                      // 11-bit saturating counter
    if (!t->in_frame) {                                // SOF (sequence Z)
        t->in_frame = true; t->phase = false; t->have_pend = false;
        deframe_reset(t);
        t->pend_tx = false;                            // a new pause cancels a pending reply
        t->n_sof++;
        return 1;
    }
    if (cnt < 40) { t->in_frame = false; t->n_ferr++; t->n_bad++; return 0; }
    int h = (cnt < 130) ? 2 : (cnt < 194) ? 3 : 4;
    if (!t->phase) {                                   // previous pause at bit start
        if (h == 2)      { push1(t, 0); t->phase = false; }          // Z
        else if (h == 3) { push1(t, 1); t->phase = true;  }          // X
        else             { t->in_frame = false; t->n_ferr++; t->n_bad++; }   // Z,(none),Z illegal
    } else {                                           // previous pause in the middle
        if (h == 2)      { push1(t, 1); t->phase = true;  }          // X
        else if (h == 3) { push1(t, 0); push1(t, 0); t->phase = false; }   // Y,Z
        else             { push1(t, 0); push1(t, 1); t->phase = true;  }   // Y,X
    }
    return 0;
}

// ------------------------------------------------------------------ transmitter (nfc_tx.v)
static uint8_t TAG_FUNC(tx_byte)(const nfc_tag_t *t, int tbi) {
    switch (t->kind) {
    case K_ATQA: return tbi == 0 ? 0x44 : 0x00;
    case K_ACOL: return cl_byte(t, t->cl2, (t->t_off + tbi) & 7);
    case K_SAK:  return t->t_sak;
    case K_READ: return tag_mem_byte(t, (uint8_t)(((t->raddr << 2) + tbi) & 63));
    case K_ACK:  return 0x0A;
    default:     return 0x00;
    }
}

int TAG_FUNC(tag_reply_bits)(const nfc_tag_t *t, uint8_t *bits, int max_bits) {
    if (!t->pend_tx) return 0;
    int n = 0;
#define PUT(v) do { if (n < max_bits) bits[n] = (uint8_t)(v); n++; } while (0)
    PUT(1);                                            // SOF
    uint16_t crc = 0x6363;
    for (int bi = 0; bi < t->t_nbytes; bi++) {
        uint8_t v = tx_byte(t, bi);
        int p0 = (bi == 0) ? t->t_first : 0;
        if (t->t_short) {                              // 4-bit ACK / NAK
            for (int k = 0; k < 4; k++) PUT((v >> k) & 1);
            return n;
        }
        for (int k = p0; k < 8; k++) { int b = (v >> k) & 1; PUT(b); crc = crc_step(crc, b); }
        PUT(parity_odd(v));
    }
    if (t->t_crc) {
        uint8_t c[2] = {(uint8_t)(crc & 0xFF), (uint8_t)(crc >> 8)};
        for (int j = 0; j < 2; j++) {
            for (int k = 0; k < 8; k++) PUT((c[j] >> k) & 1);
            PUT(parity_odd(c[j]));
        }
    }
#undef PUT
    return n;
}

#ifdef TAG_SLOTS_REF
int build_slots_ref(nfc_tag_t *t, uint32_t *w, int max_words) {
    uint8_t bits[1 + 18 * 9];
    int nb = tag_reply_bits(t, bits, (int)sizeof bits);
    int nslots = (t->t_one ? 8 : 0) + nb * 16 + 1;     // + final 0 pad
    int nw = 1 + (nslots + 31) / 32;
    if (nb == 0 || nw > max_words) return 0;
    memset(w, 0, (size_t)nw * 4);
    w[0] = (uint32_t)(nslots - 1);
    int s = t->t_one ? 8 : 0;                           // 1236/fc: one extra half bit of silence
    for (int i = 0; i < nb; i++) {
        int first = bits[i] ? 0 : 8;                   // '1': modulated first half, '0': second half
        for (int k = 0; k < 8; k += 2) {
            int q = s + first + k;
            w[1 + q / 32] |= 1u << (q % 32);
        }
        s += 16;
    }
    return nslots;
}
#endif

// Reply slots, streamed (1.1).  Same slot words as the per-bit reference (build_slots_ref, the 1.0
// code, kept for the host-side equivalence test sim/test_slots.c): every reply bit becomes 16 slots,
// '1' = subcarrier in the first half (slots 0,2,4,6 -> 0x0055), '0' = second half (0x5500).
// tag_slots_begin() packs the reply bits bytewise (SOF, data + odd parity, CRC_A + parity: ~20 steps
// for an 18-byte READ reply); tag_slots_next() expands two bits per 32-slot word on demand, so the
// time to queue a reply no longer grows with its length.
static inline uint16_t crc_byte(uint16_t c, uint8_t v) {          // CRC_A, LSB first, = 8 x crc_step
    v ^= (uint8_t)c;
    v ^= (uint8_t)(v << 4);
    return (uint16_t)((c >> 8) ^ ((uint16_t)v << 8) ^ ((uint16_t)v << 3) ^ (v >> 4));
}

typedef struct { uint64_t acc; int n, w; uint32_t *bb; } bitpack_t;

static inline void TAG_FUNC(pack)(bitpack_t *p, uint32_t v, int len) {
    p->acc |= (uint64_t)v << p->n;
    p->n += len;
    while (p->n >= 32) { p->bb[p->w++] = (uint32_t)p->acc; p->acc >>= 32; p->n -= 32; }
}

int TAG_FUNC(tag_slots_begin)(const nfc_tag_t *t, tag_slotgen_t *g, int max_words) {
    if (!t->pend_tx) return 0;
    const int p0 = t->t_first;
    const bool shrt = t->t_short && t->t_nbytes;           // as tag_reply_bits: a 4-bit frame needs a byte
    const int nb = shrt ? 1 + 4
                 : 1 + (t->t_nbytes ? 9 * t->t_nbytes - p0 : 0) + (t->t_crc ? 18 : 0);
    const int nslots = (t->t_one ? 8 : 0) + nb * 16 + 1;   // + final 0 pad
    const int nw = 1 + (nslots + 31) / 32;
    if (nw > max_words) return 0;
    bitpack_t p = {0, 0, 0, g->bb};
    pack(&p, 1, 1);                                        // SOF
    if (shrt) {
        pack(&p, tx_byte(t, 0) & 0x0Fu, 4);                // 4-bit ACK / NAK
    } else {
        uint16_t crc = 0x6363;
        for (int bi = 0; bi < t->t_nbytes; bi++) {
            uint8_t v = tx_byte(t, bi);
            uint32_t f = (uint32_t)v | ((uint32_t)parity_odd(v) << 8);
            if (bi == 0 && p0) {
                pack(&p, f >> p0, 9 - p0);
                for (int k = p0; k < 8; k++) crc = crc_step(crc, (v >> k) & 1);
            } else {
                pack(&p, f, 9);
                crc = crc_byte(crc, v);
            }
        }
        if (t->t_crc) {
            uint8_t c0 = (uint8_t)(crc & 0xFF), c1 = (uint8_t)(crc >> 8);
            pack(&p, (uint32_t)c0 | ((uint32_t)parity_odd(c0) << 8), 9);
            pack(&p, (uint32_t)c1 | ((uint32_t)parity_odd(c1) << 8), 9);
        }
    }
    if (p.n) g->bb[p.w] = (uint32_t)p.acc;
    g->nbits = nb; g->i = 0;
    g->acc = 0; g->n = t->t_one ? 8 : 0;                   // 1236/fc: one extra half bit of silence
    g->hdr = (uint32_t)(nslots - 1); g->words = nw; g->hdr_sent = false;
    return nslots;
}

uint32_t TAG_FUNC(tag_slots_next)(tag_slotgen_t *g) {
    if (!g->hdr_sent) { g->hdr_sent = true; return g->hdr; }
    while (g->n < 32 && g->i < g->nbits) {
        int b = (int)((g->bb[g->i >> 5] >> (g->i & 31)) & 1u);
        g->i++;
        g->acc |= (uint64_t)(b ? 0x0055u : 0x5500u) << g->n;
        g->n += 16;
    }
    uint32_t w = (uint32_t)g->acc;
    g->acc >>= 32;
    g->n = g->n > 32 ? g->n - 32 : 0;
    return w;
}

// ------------------------------------------------------------------ command decode at EOF (nfc_core.v)
static bool wr_ok(const nfc_tag_t *t, int p) {
    if (p < 2 || p == 3) return false;
    if (p == 2) return true;
    if (p >= 4 + t->rw_pages) return false;
    if (p < 8) return !((t->lock0 >> p) & 1);
    return !((t->lock1 >> (p - 8)) & 1);
}

static void TAG_FUNC(set_tx)(nfc_tag_t *t, int kind, int nbytes, int first, bool crc, bool shrt) {
    t->kind = (uint8_t)kind; t->t_nbytes = (uint8_t)nbytes; t->t_first = (uint8_t)first;
    t->t_crc = crc; t->t_short = shrt; t->pend_tx = true;
}

static void TAG_FUNC(rx_eof_decode)(nfc_tag_t *t) {
    if (!t->in_frame) { t->pend_tx = false; return; }
    // nfc_rx EOF: if the last pause was a Z it was the EOF logic-0 -> drop it
    t->in_frame = false;
    if (t->phase && t->have_pend) deframe_bit(t, t->pend);
    t->have_pend = false;
    t->n_eof++;

    bool rx_ok = false, rx_bad = false;
    t->t_one = t->last_one;
    t->pend_tx = false;
    const uint8_t nb = t->nb, bpos = t->bpos;
    const uint8_t part = (uint8_t)(bpos ? (t->sh >> (8 - bpos)) : 0);
    const uint8_t cmd = t->rb[0], nvb = t->rb[1];
    const int vbits = ((nvb >> 4) & 7) * 8 + (nvb & 7);
    const int kbits = (vbits - 16) & 63;
    const int nbits = (nb * 8 + bpos) & 127;
    const bool crc_ok = (t->rcrc == 0) && (bpos == 0);
    const bool std_ok = t->par_ok && !t->ovf;
    const bool sel_cmd = (cmd == 0x93 && t->state == S_READY1) || (cmd == 0x95 && t->state == S_READY2);

    // log
    t->last_nb = nb; t->last_bpos = bpos;
    for (int i = 0; i < 9; i++) t->last_rx[i] = (i < 7) ? t->rb[i] : 0;
    if (nb == 0) t->last_rx[0] = part;

    // UID prefix compare (kbits) against the cascade string
    const int c2sel = (cmd == 0x95);
    uint64_t clv = 0, rxv = 0;
    const int nub = (nb - 2) & 15;
    for (int b = 0; b < 5; b++) {
        clv |= (uint64_t)cl_byte(t, c2sel, b) << (8 * b);
        uint8_t v = (b < nub) ? t->rb[2 + b] : (b == nub) ? part : 0;
        rxv |= (uint64_t)v << (8 * b);
    }
    const uint64_t mask = (kbits >= 40) ? 0xFFFFFFFFFFull : ((1ull << kbits) - 1ull) & 0xFFFFFFFFFFull;
    const bool uid_match = ((rxv ^ clv) & mask) == 0;

    if (nb == 0 && bpos == 7) {
        // ---------------- short frame
        uint8_t c7 = part & 0x7F;
        if (c7 == 0x52 || (c7 == 0x26 && t->state != S_HALT)) {
            set_tx(t, K_ATQA, 2, 0, false, false);
            t->state = S_READY1; t->cl2 = false; rx_ok = true;
        }
    } else if (!std_ok) {
        rx_bad = true;
    } else if (sel_cmd && nvb == 0x70) {
        // ---------------- SELECT
        if (nb == 9 && crc_ok && uid_match) {
            set_tx(t, K_SAK, 1, 0, true, false); rx_ok = true;
            t->t_sak = (cmd == 0x93) ? 0x04 : 0x00;
            t->state = (cmd == 0x93) ? S_READY2 : S_ACTIVE;
        } else if (!crc_ok) rx_bad = true;
    } else if (sel_cmd && nb >= 2 && vbits >= 16 && vbits < 56 && !(nvb & 0x08) && nbits == vbits) {
        // ---------------- ANTICOLLISION (bit oriented)
        if (uid_match) {
            t->t_off = (uint8_t)(kbits >> 3);
            set_tx(t, K_ACOL, 5 - (kbits >> 3), kbits & 7, false, false);
            t->cl2 = (cmd == 0x95); rx_ok = true;
        }
    } else if (bpos != 0 || !crc_ok) {
        rx_bad = true;
    } else if (t->state == S_ACTIVE) {
        // ---------------- Type 2 commands
        rx_ok = true;
        if (cmd == 0x30 && nb == 4) {
            if (t->rb[1] < 16) { t->raddr = t->rb[1] & 15; set_tx(t, K_READ, 16, 0, true, false); }
            else set_tx(t, K_NAK, 1, 0, false, true);
        } else if (cmd == 0xA2 && nb == 8) {
            int wa = t->rb[1] & 15;
            if (t->rb[1] < 16 && wr_ok(t, wa)) {
                set_tx(t, K_ACK, 1, 0, false, true);
                if (wa == 2) { t->lock0 |= t->rb[4]; t->lock1 |= t->rb[5]; }
                else if (t->rw_pages > 0)
                    for (int k = 0; k < 4; k++) t->dat[((wa - 4) * 4 + k) % nrw(t)] = t->rb[2 + k];
            } else set_tx(t, K_NAK, 1, 0, false, true);
        } else if (cmd == 0x50 && nb == 4 && t->rb[1] == 0x00) {
            t->state = S_HALT; t->halted = true;
        } else {
            t->state = t->halted ? S_HALT : S_IDLE;  // unknown command
            rx_ok = false; rx_bad = true;
        }
    } else if (t->state == S_READY1 || t->state == S_READY2) {
        t->state = t->halted ? S_HALT : S_IDLE;
    }

    t->last_ok = rx_ok; t->last_bad = rx_bad;
    if (rx_ok) t->n_ok++;
    if (rx_bad) t->n_bad++;
}

int TAG_FUNC(tag_rx_eof_begin)(nfc_tag_t *t, tag_slotgen_t *g, int max_words) {
    if (!t->in_frame) return 0;
    rx_eof_decode(t);
    if (!t->pend_tx) return 0;
    int ns = tag_slots_begin(t, g, max_words);
    if (ns) t->n_reply++;
    return ns;
}

int TAG_FUNC(tag_rx_eof)(nfc_tag_t *t, uint32_t *words, int max_words) {
    tag_slotgen_t g;
    int ns = tag_rx_eof_begin(t, &g, max_words);
    for (int i = 0; ns && i < g.words; i++) words[i] = tag_slots_next(&g);
    return ns;
}
