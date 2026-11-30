# fw_test/1.1 — firmware 1.1 for the 2x2 chip (M3), 29 Nov 2026

Not merged into pico/ yet: the repo stays on 1.0b until 1.1 passes M3 on the bench.
host.py and session.py ARE updated in pico/ (backward compatible: they read rw from the Pico's cfg).

## Changes vs 1.0b
| Area | 1.1 |
|---|---|
| Defaults | RW_PAGES 12 (`rw=12`), `cc=rw` — the 2x2 chip |
| Reply timing | streamed: decode + reply set-up + first FIFO words, rest generated while the reply is sent (`tag_rx_eof_begin` / `tag_slots_next`). Critical path no longer grows with the reply length |
| LM | `cfg lm=off`: tag decodes and logs, never modulates (GP4/GP5 stay low SIO); counted as `quiet=` in `tag` |
| tm | `tm reset` works (1.0b parsed it as `tm`); `proc` now = decode + set-up + first FIFO fill |
| RC522 | `rd ...` commands, SPI0 GP16-21 (see below) |
| P1 checks | rw taken from the Pico's cfg (or `--rw N`); c08 uses the first non-writable page (ROM page, or page 16 at rw=12); `p3` assumes rw=12 |

## RC522 wiring (3.3 V)
SDA/SS GP17 (pin 22) · SCK GP18 (24) · MOSI GP19 (25) · MISO GP16 (21) · RST GP20 (26) · GND (23) · 3.3V 3V3(OUT) (36) · IRQ not used

## rd commands (one answer line each, starting with "rd ")
`rd init` (prints VersionReg) · `rd on|off` (field) · `rd reqa|wupa` · `rd id [wupa]` (full select, 4/7-byte UID) ·
`rd read <page>` · `rd write <page> <8 hex>` · `rd dump [pages]` (select + READ every 4 pages; NTAG213: 45) ·
`rd halt` · `rd poll <n> [ms]` (REQA n times) · `rd raw <hex> [lastbits]` · `rd rawc <hex>` (CRC_A appended) ·
`rd reg <addr> [val]` · `rd cfg modwidth=0x26 gain=4 drive=0x3F`

## Checks done before release (cloud build: pico-sdk 2.1.1, arm-none-eabi-gcc 13.2.1)
- sim/test_slots.c: streamed generator == 1.0 per-bit builder, 2 000 000 random reply states, 0 mismatches
- run_all.sh: see run_all_1.1_20261129.log (codec at rw 2 and 12, host, PIO sweep incl. rw=12 corner, cocotb C port == RTL)
- builds with no warnings
