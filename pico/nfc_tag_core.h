// nfc_tag_core.h - portable C port of src/nfc_rx.v + src/nfc_core.v + src/nfc_tx.v (bit-exact behaviour)
//
// The PIO front end delivers one number per reader pause: the count of carrier cycles between the
// previous pause end and this pause end (= `cnt` of nfc_rx at the `ev` pulse).  The firmware calls
//   tag_rx_interval(cnt)  for every pause end,
//   tag_rx_eof()          once no pause has followed for >= 300 carrier cycles,
// and gets back the reply as PIO slots (one slot = 8 carrier cycles of load modulation on/off).
//
// No pico-sdk dependency: built for the Cortex-M33 and for the host (ctypes tests in sim/).
// SPDX-License-Identifier: Apache-2.0
#ifndef NFC_TAG_CORE_H
#define NFC_TAG_CORE_H
#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { S_IDLE = 0, S_READY1 = 1, S_READY2 = 2, S_ACTIVE = 3, S_HALT = 4 };
enum { K_ATQA = 0, K_ACOL, K_SAK, K_READ, K_ACK, K_NAK, K_NONE };

#define TAG_MAX_SLOT_WORDS 96       /* 18 bytes READ reply: (1+162) bits * 16 + 8 + 1 slots < 96*32 */

typedef struct {
    // ---- configuration (straps / build options of the chip)
    uint8_t  uid_cfg;               // ui[7:4] -> low nibble of UID byte 6
    uint8_t  rw_pages;              // RW_PAGES parameter (0..12); chip = 2
    uint8_t  cc3;                   // CC byte 3 (access): 0x00 = RW (chip), 0x0F = read-only (Option A)
    // ---- nfc_rx (Miller decoder)
    bool     in_frame, phase, have_pend, pend, last_one;
    // ---- deframer
    uint8_t  rb[7];
    uint8_t  nb, bpos, sh;
    bool     par_ok, ovf;
    uint16_t rcrc;
    // ---- core state
    uint8_t  state;
    bool     halted, cl2;
    uint8_t  lock0, lock1;
    uint8_t  dat[48];
    // ---- reply descriptor of the last EOF
    uint8_t  kind, t_nbytes, t_first, t_off, raddr, t_sak;
    bool     t_crc, t_short, t_one, pend_tx;
    // ---- statistics / log of the last frame
    uint32_t n_sof, n_eof, n_ok, n_bad, n_ferr, n_reply;
    uint8_t  last_rx[9];            // bytes of the last frame (up to 9, incl. CRC when it fits)
    uint8_t  last_nb, last_bpos;
    bool     last_ok, last_bad;
} nfc_tag_t;

void tag_init(nfc_tag_t *t, uint8_t uid_cfg, uint8_t rw_pages, uint8_t cc3);   // = rst_n low
uint8_t tag_mem_byte(const nfc_tag_t *t, uint8_t a);                            // 0..63

// returns 1 if this pause end was a start of frame (caller cancels any reply still queued)
int  tag_rx_interval(nfc_tag_t *t, uint32_t cnt);

// End of frame.  Returns the number of reply slots S+1 (0 = no reply) and fills
//   words[0]   = S              (header for nfc_tag_tx: S+1 slots are sent, the last one is 0)
//   words[1..] = slot bits, LSB first
// The 8 leading zero slots of the 1236/fc FDT case (last bit '1') are included.
int  tag_rx_eof(nfc_tag_t *t, uint32_t *words, int max_words);

// Streaming reply (1.1): the same slot words as tag_rx_eof(), produced one word at a time so the
// firmware can queue a reply right after decoding and finish it while it is being transmitted.
typedef struct {
    uint32_t bb[6];                 // packed reply bits, LSB first (<= 163 bits)
    int      nbits, i;              // number of bits, next bit to expand
    uint64_t acc;                   // slot accumulator
    int      n;                     // valid slots in acc
    uint32_t hdr;                   // words[0] = S
    int      words;                 // total words incl. header
    bool     hdr_sent;
} tag_slotgen_t;

// End of frame, streaming form: decode exactly as tag_rx_eof() and prepare the generator.
// Returns S+1 (0 = no reply); then call tag_slots_next() 1 + (S+1+31)/32 times.
int  tag_rx_eof_begin(nfc_tag_t *t, tag_slotgen_t *g, int max_words);
uint32_t tag_slots_next(tag_slotgen_t *g);
// Generator only (no decode), for tests: reply of the current descriptor in *t.
int  tag_slots_begin(const nfc_tag_t *t, tag_slotgen_t *g, int max_words);

// Reply bits (SOF + data + parity + CRC) of the last tag_rx_eof(), for logging / tests.
int  tag_reply_bits(const nfc_tag_t *t, uint8_t *bits, int max_bits);

#ifdef __cplusplus
}
#endif
#endif
