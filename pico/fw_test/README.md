# fw_test — M2 READ-reply lateness (28 Nov 2026)

Finding: on hardware, P1 c06_read / c07_write fail; tag stats show `late` += 2 per run (both READ
replies dropped by the 78 us guard). Short replies pass with exact FDT. rw=2 and rw=12 behave the same.

| Image | Change vs 1.0 | Purpose |
|---|---|---|
| tiny_nfc_pico_1.0a-tm.uf2 | `tm` / `tm reset` commands only (EOF timing per reply kind) | measure: is tag_rx_eof too slow for READ? |
| tiny_nfc_pico_1.0b.uf2 | 1.0a + word-wise slot builder (build_slots) | fix candidate |

`tm` prints per reply kind: n, det = last pause end -> EOF processing start (us, last/max),
proc = time inside tag_rx_eof (us, last/max), total_max vs guard (78 us).

1.0b checks done before release (cloud build, pico-sdk 2.1.1, arm-none-eabi-gcc 13.2.1):
- build_slots fast == build_slots_ref (old per-bit code): 2 000 000 random reply states, 0 mismatches (eq_test.c)
- sim/run_all.sh: test_codec PASS, test_host PASS, test_p1_sim --sweep PASS (FDT 1172/1236 exact, late=0, negative checks OK)
- Toolchain check: unchanged 1.0 source rebuilt here = shipped tiny_nfc_pico.uf2 except 2 bytes (build info)

sha256
- 1.0a-tm: a60f5c4159033a4a53f8b765586d328a5450bd744edfbb5b7fef9be6ff21154f
- 1.0b:    df984349809c62e912d9de875c37426ac3fbbf1308b50a62103ab12a2035a0e9

Sources: *_1.0b.c and *.diff (against pico/ at 1635ba4). Repo sources are NOT changed yet:
apply only after 1.0b passes M2 on hardware.
