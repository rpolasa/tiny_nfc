![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# tiny_nfc — ISO/IEC 14443A / NFC Forum Type 2 tag on Tiny Tapeout (SKY130, analog 2x2)

Semi-passive NFC tag on a Tiny Tapeout analog 2x2 tile. It has two on-chip RF front ends (clock recovery from
the 13.56 MHz carrier plus a missing-pulse pause detector), selected with `uio[1]`:
- a full-custom transistor-level AFE hard macro (`nfc_afe_ana`, primary);
- the original front end built from sky130 standard cells plus passive macros (fallback).

They feed an ISO 14443-3A / Type 2 protocol core with 48 bytes of writable NDEF memory, clocked by the recovered
carrier. Load modulation drives an external MOSFET from `uo[0]`; `ua[1]` is an analog test-mux output.
Top module `tt_um_rakesh_tiny_nfc`, shuttle TTSKY26e. The previous 1x2 build is tagged `tt-1x2-precheck-ok`.

- [Project documentation (datasheet page)](docs/info.md)
- [Emulation plan: Pico 2 W → FPGA → silicon](docs/EMULATION.md) and the [Pico 2 W firmware](pico/README.md)

| Item | Result |
|---|---|
| Footprint | TT analog 2x2 (334.88 × 225.76 µm), 2 analog pins: `ua[0]` RF_IN, `ua[1]` analog test-mux output |
| Protocol | REQA/WUPA, 7-byte UID cascade with bit-split anticollision, SELECT, READ, WRITE (pages 4-15, lockable), HLTA; NDEF URI record preloaded |
| Frame delay time | 1172 / 1236 carrier cycles: exact in emulation mode (RTL and gate level); RF mode +1 to +3 cycles from the pause-detector release (RTL with AFE-derived timing), trimmable with FDT_TRIM (ui[3:2]) |
| Magic / KLayout DRC | 0 / 0 |
| LVS (Netgen) | chip: match; `nfc_afe_ana` macro: unique match, no property errors |
| STA (LibreLane 3.0.14, 9 corners, 50 ns) | setup +28.2 ns, hold +0.12 ns |
| Transistor-level AFE (ngspice, 7 PVT corners, post-layout) | no false pauses, pause-detect margin ≥ 0.27 µs (C extraction) / ≥ 0.30 µs (routed supply-wire R), 35–74 µA |
| AFE supply integrity (shared VDPWR with the digital core, routed macro supply R) | no self-oscillation in pauses at any corner, -40…125 °C, 1.62–1.98 V |
| Full chip (SPICE AFE + gate-level netlist, READ-ID at 1.5 A/m) | 160/160 pauses, 5/5 replies decoded at the reader, FDT +0.67 cycle |
| Tiny Tapeout precheck | 16/16 pass locally on 2026-11-27 ([report](flow/precheck_results.md)) |
| Verification | cocotb RTL core + top level (AFE select, hybrid, test mux), gate level, firmware C port == RTL on 1200 random frames |

## Repository layout

```
info.yaml, docs/info.md   Tiny Tapeout metadata and datasheet page
gds/, lef/                submission views (custom GDS: hardened with LibreLane on the TT analog 2x2 DEF)
src/project.v             blackbox stub with power pins (used by the TT actions)
src/nfc_*.v               design: nfc_top (TT top), nfc_core, nfc_rx, nfc_tx, nfc_afe (std-cell AFE), nfc_afe_ana (macro stub)
analog/ana/               transistor-level AFE: netlist generator, PVT corners, test-mux buffer (see README)
analog/spice/             std-cell AFE netlist, testbenches, PVT corner sweep (corners.csv)
analog/fullchip/          full-chip co-simulation (reader + board + SPICE AFE + gate-level netlist), figures
analog/layout/            passive macros nfc_res320k / nfc_cap1p; nfc_afe_ana/ = AFE macro layout generator + views
flow/                     LibreLane config, TT analog DEF template, signoff metrics, precheck report
model/                    ISO 14443A reference model, link-budget / range model
test/                     cocotb: RTL (make), top level (make TOP=yes), gate level (GATES=yes), C port vs RTL (test_cport)
pico/                     Raspberry Pi Pico 2 W emulation firmware (PIO + C), host.py, prebuilt .uf2
```

## Reproducing the flow

Inside the [IIC-OSIC-TOOLS](https://github.com/iic-jku/IIC-OSIC-TOOLS) container (`PDK_ROOT=/foss/pdks`):

```
make model rtl macros lvs-macros corners harden gl submit
```

`make harden` runs LibreLane with `flow/config.json`; `make submit` copies the final GDS/LEF into `gds/`, `lef/`.

## Testing without RF

`ui[0]` = 1 selects emulation mode: the `clk` pin replaces the recovered carrier and `ui[1]` is the pause
input, so the whole protocol can be driven from the demo board's RP2040 or the Pico 2 W reader
(`pico/host.py p3`).

## What is Tiny Tapeout?

Tiny Tapeout is an educational project that aims to make it easier and cheaper than ever to get your
digital and analog designs manufactured on a real chip. To learn more and get started, visit
https://tinytapeout.com.

- Analog projects: [analog specs page](https://tinytapeout.com/specs/analog/)
- [Enabling GitHub Pages](https://tinytapeout.com/faq/#my-github-action-is-failing-on-the-pages-part)
- [FAQ](https://tinytapeout.com/faq/) · [Join the community](https://tinytapeout.com/discord)
- [Submit your design to the next shuttle](https://app.tinytapeout.com/)

## License

Apache-2.0, see [LICENSE](LICENSE).
