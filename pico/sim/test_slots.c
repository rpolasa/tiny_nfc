// test_slots.c - host check of the streamed reply slot generator (firmware 1.1: tag_slots_begin /
// tag_slots_next, used by core 1 and by tag_rx_eof) against the per-bit reference build_slots_ref
// (the 1.0 code), for random reply states of every kind: same S+1 and the same slot words.
//   gcc -O2 -I.. sim/test_slots.c -o sim/build/test_slots && sim/build/test_slots
#define TAG_SLOTS_REF
#include "../nfc_tag_core.c"
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    long iters = argc > 1 ? atol(argv[1]) : 300000, fails = 0, nz = 0;
    srand(12345);
    for (long it = 0; it < iters; it++) {
        nfc_tag_t t; tag_init(&t, rand() & 15, rand() % 13, (rand() & 1) ? 0x0F : 0);
        t.lock0 = rand(); t.lock1 = rand(); for (int i = 0; i < 48; i++) t.dat[i] = rand();
        t.kind = rand() % 7; t.t_crc = rand() & 1; t.t_short = (rand() % 4) == 0; t.t_one = rand() & 1;
        t.t_first = (rand() & 1) ? rand() % 8 : 0; t.raddr = rand() & 15; t.t_off = rand() % 5;
        t.cl2 = rand() & 1; t.t_sak = rand(); t.pend_tx = (rand() % 8) != 0;
        t.t_nbytes = rand() % ((t.t_crc ? 16 : 18) + 1);
        uint32_t a[TAG_MAX_SLOT_WORDS], b[TAG_MAX_SLOT_WORDS];
        memset(a, 0xA5, sizeof a); memset(b, 0x5A, sizeof b);
        int mw = (rand() % 10 == 0) ? 1 + rand() % TAG_MAX_SLOT_WORDS : TAG_MAX_SLOT_WORDS;
        int ra = build_slots_ref(&t, a, mw);
        tag_slotgen_t g;
        int rb = tag_slots_begin(&t, &g, mw);
        int nw = ra ? 1 + (ra + 31) / 32 : 0;
        if (rb) for (int i = 0; i < g.words; i++) b[i] = tag_slots_next(&g);
        if (ra) nz++;
        if (ra != rb || (rb && g.words != nw) || memcmp(a, b, (size_t)nw * 4)) {
            if (fails++ < 5) printf("FAIL it=%ld kind=%d nbytes=%d crc=%d short=%d one=%d first=%d ref=%d gen=%d\n",
                                    it, t.kind, t.t_nbytes, t.t_crc, t.t_short, t.t_one, t.t_first, ra, rb);
        }
    }
    printf("slot generator: %ld random reply states (%ld with a reply), %ld mismatches: %s\n",
           iters, nz, fails, fails ? "FAIL" : "OK");
    return fails != 0;
}
