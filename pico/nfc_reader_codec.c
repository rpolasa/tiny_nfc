// nfc_reader_codec.c - see nfc_reader_codec.h.  Mirrors model/iso14443a.py (miller_pause_slots) and
// the receive() / decode of test/test_nfc.py so P1 checks the same things as the cocotb test.
// SPDX-License-Identifier: Apache-2.0
#include "nfc_reader_codec.h"

int rd_pauses(const uint8_t *bits, int nbits, int pause_len, uint16_t *starts, int max, int *total,
              int *last_end) {
    int n = 0, prev = 0, t = 1;
#define ADD(slot) do { if (n < max) starts[n] = (uint16_t)((slot) * 64); n++; } while (0)
    ADD(0);                                            // SOF = Z
    for (int i = 0; i < nbits; i++) {
        int b = bits[i] & 1;
        if (b) ADD(2 * t + 1);                         // X
        else if (prev == 0) ADD(2 * t);                // Z ('0' after '0')
        prev = b;                                      // Y ('0' after '1'): no pause
        t++;
    }
    if (prev == 0) ADD(2 * t);                         // EOF: logic '0' then Y
    t += 2;
#undef ADD
    if (n > max) n = max;
    if (total) *total = t * 128;
    if (last_end) *last_end = starts[n - 1] + pause_len;
    return n;
}

void rd_apply_pauses(uint32_t *ring, uint32_t ring_words, uint32_t base, const uint16_t *starts,
                     int n, int pause_len, int value) {
    const uint32_t mask = ring_words * 32u - 1u;
    for (int i = 0; i < n; i++)
        for (int k = 0; k < pause_len; k++) {
            uint32_t p = (base + starts[i] + (uint32_t)k) & mask;
            if (value) ring[p >> 5] |= 1u << (p & 31);
            else       ring[p >> 5] &= ~(1u << (p & 31));
        }
}

static inline int smp(const uint32_t *s, int i) { return (s[i >> 5] >> (i & 31)) & 1; }

static int any_set(const uint32_t *s, int from, int to, int nper) {
    if (to > nper) to = nper;
    for (int i = from; i < to; i++) if (smp(s, i)) return 1;
    return 0;
}

int rd_decode(const uint32_t *samples, int nperiods, int last_end, uint8_t *bits, int max_bits, int *fdt) {
    int t_sof = -1;
    for (int i = last_end + 1; i < nperiods; i++)
        if (smp(samples, i) && !smp(samples, i - 1)) { t_sof = i; break; }
    if (t_sof < 0) return -1;
    if (fdt) *fdt = t_sof - last_end;
    int n = 0;
    for (int k = 0;; k++) {
        int base = t_sof + 128 * k;
        if (base + 128 > nperiods) break;
        int h1 = any_set(samples, base, base + 64, nperiods);
        int h2 = any_set(samples, base + 64, base + 128, nperiods);
        int b;
        if (h1 && !h2) b = 1;
        else if (h2 && !h1) b = 0;
        else break;
        if (k == 0) { if (b != 1) return -2; continue; }
        if (n < max_bits) bits[n] = (uint8_t)b;
        n++;
    }
    return n > max_bits ? max_bits : n;
}
