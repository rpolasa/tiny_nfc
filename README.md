![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# tiny_nfc — ISO/IEC 14443A / NFC Forum Type 2 tag on Tiny Tapeout (SKY130, analog 1x2)

Semi-passive NFC tag in one Tiny Tapeout analog tile pair: an on-chip RF front end (clock recovery from
the 13.56 MHz carrier, missing-pulse pause detector, load-modulation switch) built from sky130 standard
cells plus two passive macros (xhigh-poly resistor, MIM capacitor), and an ISO 14443-3A / Type 2 protocol
core clocked by the recovered carrier. Top module `tt_um_rakesh_tiny_nfc`, shuttle TTSKY26e.

- [Project documentation (datasheet page)](docs/info.md)
- [Emulation plan: Pico 2 W → FPGA → silicon](docs/EMULATION.md) and the [Pico 2 W firmware](pico/README.md)

| Item | Result |
|---|---|
| Footprint | TT analog 1x2 (161 × 225.76 µm), 2 analog pins: `ua[0]` RF_IN, `ua[1]` LM |
| Protocol | REQA/WUPA, 7-byte UID cascade with bit-split anticollision, SELECT, READ, WRITE, HLTA; NDEF URI record preloaded |
| Frame delay time | 1172 / 1236 carrier cycles: exact in emulation mode (RTL and gate level); RF mode +1 to +3 cycles from the pause-detector release (RTL with AFE-derived timing), trimmable with FDT_TRIM (ui[3:2]) |
| Magic / KLayout DRC | 0 / 0 |
| LVS (Netgen) | match |
| STA (LibreLane 3.0.14, 9 corners, 50 ns) | setup +32.8 ns, hold +0.11 ns |
| AFE (ngspice, 5 PVT corners) | sensitivity ≤ 20 mV pk, pause-detect margin ≥ 0.65 µs, 12–17 µA |
| Tiny Tapeout precheck | 16/16 pass locally on 2026-11-19 ([report](flow/precheck_results.md)) |
| Verification | cocotb RTL (RF + emulation + pause corners), gate level, firmware C port == RTL on random frames |

## Repository layout

```
info.yaml, docs/info.md   Tiny Tapeout metadata and datasheet page
gds/, lef/                submission views (custom GDS: hardened with LibreLane on the TT analog 1x2 DEF)
src/project.v             blackbox stub with power pins (used by the TT actions)
src/nfc_*.v               design: nfc_top (TT top), nfc_core, nfc_rx, nfc_tx, nfc_afe (structural AFE)
analog/spice/             AFE netlist, testbenches, PVT corner sweep (corners.csv)
analog/layout/            Magic scripts and views of the macros nfc_res320k / nfc_cap1p (+ LVS reports)
flow/                     LibreLane config, TT analog DEF template, signoff metrics, precheck report
model/                    ISO 14443A reference model, link-budget / range model
test/                     cocotb: RTL (make), gate level (make GATES=yes), C port vs RTL (test_cport)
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
