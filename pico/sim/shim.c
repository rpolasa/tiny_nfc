// shim.c - host-only accessors so Python (ctypes) needs no knowledge of the nfc_tag_t layout.
#include <stdlib.h>
#include "../nfc_tag_core.h"

nfc_tag_t *shim_tag_new(int uid_cfg, int rw_pages, int cc3) {
    nfc_tag_t *t = (nfc_tag_t *)calloc(1, sizeof(nfc_tag_t));
    tag_init(t, (uint8_t)uid_cfg, (uint8_t)rw_pages, (uint8_t)cc3);
    return t;
}
void shim_tag_free(nfc_tag_t *t) { free(t); }
int shim_tag_state(const nfc_tag_t *t) { return t->state; }
int shim_tag_t_one(const nfc_tag_t *t) { return t->t_one; }
int shim_tag_stat(const nfc_tag_t *t, int k) {
    const uint32_t v[] = {t->n_sof, t->n_eof, t->n_ok, t->n_bad, t->n_ferr, t->n_reply};
    return (int)v[k];
}
