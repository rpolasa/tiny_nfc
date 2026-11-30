// Equivalence: fast build_slots (via tag_rx_eof path is static) vs build_slots_ref, random reply states.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nfc_tag_core.h"
int build_slots_ref(nfc_tag_t *t, uint32_t *w, int max_words);
int build_slots_fast(nfc_tag_t *t, uint32_t *w, int max_words);
int main(void) {
    srand(12345); long fails = 0, n = 0, nz = 0;
    for (int it = 0; it < 2000000; it++) {
        nfc_tag_t t; tag_init(&t, rand() & 15, rand() % 13, (rand() & 1) ? 0x0F : 0);
        t.lock0 = rand(); t.lock1 = rand(); for (int i = 0; i < 48; i++) t.dat[i] = rand();
        t.kind = rand() % 7; t.t_crc = rand() & 1; t.t_short = (rand() % 4) == 0; t.t_one = rand() & 1;
        t.t_first = (rand() & 1) ? rand() % 8 : 0; t.raddr = rand() & 15; t.t_off = rand() % 5;
        t.cl2 = rand() & 1; t.t_sak = rand(); t.pend_tx = (rand() % 8) != 0;
        int maxb = t.t_crc ? 16 : 18; t.t_nbytes = rand() % (maxb + 1);
        uint32_t a[96], b[96]; memset(a, 0xA5, sizeof a); memset(b, 0x5A, sizeof b);
        int mw = (rand() % 10 == 0) ? 1 + rand() % 96 : 96;
        int ra = build_slots_ref(&t, a, mw), rb = build_slots_fast(&t, b, mw);
        n++; if (ra) nz++;
        int nw = ra ? 1 + (ra + 31) / 32 : 0;
        if (ra != rb || memcmp(a, b, nw * 4)) { if (fails++ < 5) printf("FAIL it=%d kind=%d nb=%d crc=%d sh=%d one=%d p0=%d ra=%d rb=%d\n", it, t.kind, t.t_nbytes, t.t_crc, t.t_short, t.t_one, t.t_first, ra, rb); }
    }
    printf("%ld cases (%ld with a reply), %ld mismatches\n", n, nz, fails);
    return fails != 0;
}
