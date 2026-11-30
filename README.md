![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# tiny_nfc v7 - ISO/IEC 14443A / NFC Forum Type 2 tag on Tiny Tapeout (SKY130, analog 2x2)

Semi-passive NFC tag on a Tiny Tapeout analog 2x2 tile. v7 (30 Nov 2026) splits the die into a digital region
(x < 124 um, under the digital pins) and an analog region (x >= 124 um, over the ua pins) with two hard macros:
- `nfc_afe_ana` - the transistor-level AFE (clock recovery, missing-pulse pause detector, test-mux buffer),
  macro v4, reused unchanged from the signed-off v6 tile;
- `nfc_envpd` - new envelope pause detector whose threshold tracks the carrier amplitude (0.4 / 0.6 of the
  envelope), comes from an external reference on ua[1], or is fixed (30/45, 60/90 mV).
The standard-cell AFE of v6 is removed. The protocol core runs from the recovered carrier or, new in v7, from
the clk pin continuously; 4 writable bytes (RW_PAGES = 1). Load modulation drives an external MOSFET from uo[0].
Top module `tt_um_rakesh_tiny_nfc`, shuttle TTSKY26e.

- [Project documentation (datasheet page)](docs/info.md)
- Build and signoff with gates: `./run_v7.sh` (stops at the first failed gate; submit v7 only on "ALL GATES PASS")

## Repository layout

```
info.yaml, docs/info.md   Tiny Tapeout metadata and datasheet page
gds/, lef/                submission views (custom GDS: hardened with LibreLane on the TT analog 2x2 DEF)
src/project.v             blackbox stub with power pins (used by the TT actions)
src/nfc_*.v               design: nfc_top (TT top), nfc_core, nfc_rx, nfc_tx, nfc_afe_ana / nfc_envpd (macro stubs)
analog/ana/               AFE v4 netlist, gen_nfc_envpd.py (v7 envelope detector), corners_v7.py, mc/, supply/
analog/fullchip/          full-chip co-simulation (reader + board + SPICE AFE + gate-level netlist), figures
analog/layout/            nfc_afe_ana/ = AFE macro v4 views (unchanged); nfc_envpd/ = envelope macro generator + views
flow/                     LibreLane config, TT analog DEF template, signoff metrics, precheck report
model/                    ISO 14443A reference model, link-budget / range model
test/                     cocotb: RTL (make), top level (make TOP=yes), gate level (GATES=yes), C port vs RTL (test_cport)
pico/                     Raspberry Pi Pico 2 W emulation firmware (PIO + C), host.py, prebuilt .uf2
```

## Reproducing the flow

Inside the [IIC-OSIC-TOOLS](https://github.com/iic-jku/IIC-OSIC-TOOLS) container (`PDK_ROOT=/foss/pdks`):

```
make v7        # = ./run_v7.sh: rtl, envpd macro, post-layout corners, harden, gates, gl, submit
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
