# fw_test/1.1b — RC522 scope sync + rd fixes (29 Nov 2026)

rc522.c only (core 0) + version string; tag code unchanged (test_slots, test_codec, test_host PASS).
- GP22 (Pico pin 29): scope sync. High from just before StartSend until the RC522 exchange ends
  (reply received or timeout). The RF frame starts about one SPI register write (~5 us) after the
  rising edge. Use it as CH2 edge trigger (rising, 1.65 V).
- `rd id` / `rd dump`: one retry on timeout (ISO 14443-3: a tag left in READY/ACTIVE goes back to
  IDLE silently on the first REQA).
- `rd poll n [ms]`: WUPA + HLTA each round, so standard tags and tiny_nfc both answer every round.
sha256 tiny_nfc_pico_1.1b.uf2: e15d8a87f6a8d5bb0799eecd793d6e464ec53610b26e0fff91d7744d50580c98
