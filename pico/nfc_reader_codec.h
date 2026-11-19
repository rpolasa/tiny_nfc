// nfc_reader_codec.h - ISO 14443A reader (PCD) frame coding for the PIO reader, portable C
//
// Time unit: one carrier period.  The PIO reader consumes one TX bit per period (1 = carrier on,
// 0 = pause) and returns one LM sample per period, so a frame is just a set of cleared bits in the
// TX stream and the tag response is a bit vector of samples.
// SPDX-License-Identifier: Apache-2.0
#ifndef NFC_READER_CODEC_H
#define NFC_READER_CODEC_H
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RD_MAX_PAUSES 160

// Modified Miller: pause start periods of a frame (bits = 0/1 per data bit, incl. parity).
// Returns the number of pauses; *total = frame length in periods (incl. EOF), *last_end = period of
// the first carrier cycle after the last pause (the FDT reference).
int rd_pauses(const uint8_t *bits, int nbits, int pause_len, uint16_t *starts, int max, int *total,
              int *last_end);

// Clear (value=0) or restore (value=1) the pause bits in a ring of 32-bit TX words.
// base = period index of the frame start in the ring, ring_words must be a power of two.
void rd_apply_pauses(uint32_t *ring, uint32_t ring_words, uint32_t base, const uint16_t *starts,
                     int n, int pause_len, int value);

// Decode a tag response.  sample(i) = bit i of samples (LSB first), period i relative to frame start.
// Returns the number of decoded bits after SOF (written to bits), -1 if no modulation was found,
// -2 if the first bit was not a SOF '1'.  *fdt = first modulated period - last_end.
int rd_decode(const uint32_t *samples, int nperiods, int last_end, uint8_t *bits, int max_bits, int *fdt);

#ifdef __cplusplus
}
#endif
#endif
