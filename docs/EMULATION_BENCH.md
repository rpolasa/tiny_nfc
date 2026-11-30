# tiny\_nfc — MCU & FPGA Emulation Bench

> Exported 2026-11-30 from the Claude Doc "tiny_nfc — MCU & FPGA Emulation Bench" (https://claude.ai/artifact/JZBHwUnGZfifZhKidBQqCp, rev 34). The live doc is the master; two embedded diagrams are replaced by text placeholders. Supersedes the 19 Nov plan in docs/EMULATION.md for the 2x2 build.

Nov 28, 2026 · @Rakesh P

## Purpose and scope

The bench uses one analog board (E2) and two digital emulators. The Pico 2 W runs a cycle-exact C port of the tag. The iCEBreaker runs the unchanged tapeout RTL. When silicon returns, the same bench drives the 2x2 chip. This document updates `docs/EMULATION.md` (19 Nov plan, 1x2 build) for the 2x2 revision submitted on 27 Nov: revision 1635ba45, TT PR #185.

The table lists the stages. Each stage reuses the hardware of the one before it.

| Stage | Emulator | Front end | What it proves | Status |
| --- | --- | --- | --- | --- |
| P1 loopback | Pico: reader + tag | 2 jumpers | firmware reader and tag pass the 11 cocotb checks; FDT 1172 / 1236 | PIO simulated; hardware run pending |
| P2 RF tag | Pico: tag | E2 board + PN532 / phones | real-field interoperability, antenna Q, LM range, phone command log | E2 netlist check pending |
| E1 digital | iCEBreaker: `nfc_top.v` in emulation mode, Pico P3 as reader | none | the Verilog itself, cycle-exact, with the TT emulation-mode interface | RTL wrapper to write |
| E2 RF | iCEBreaker: `nfc_top.v` in RF / hybrid mode | E2 board | the Verilog in a real field, on a recovered clock that stops during pauses | after E1 |
| S1–S3 silicon | TT chip on the demo board | E2 board + Pico | the chip in emulation, hybrid and RF mode, with the same scripts | after silicon returns (about May 2027) |

Emulation cannot prove the on-chip AFE: the transistor-level `nfc_afe_ana` and the std-cell fallback. Their PVT, post-layout and Monte Carlo results are in the 2x2 revision doc. Instead, E2 reproduces their behaviour: a recovered square carrier, and a pause flag whose detection delay can be set. That way the system margins (antenna Q, ring-down, pause window, LM depth) are checked with real readers.

For the 2x2 build, three things changed against the 1x2 plan:

- there is no on-chip LM switch, so `lm=onchip`, Q2 / R4 and test T15's 575 Ω path no longer have a silicon counterpart;
- the default memory image is RW\_PAGES = 12, so use `cfg rw=12` (the firmware default is still 2);
- the new modes are HYBRID (uio\[0\] = 1), AFE\_SEL (uio\[1\]) and the analog test mux on ua\[1\].

## Chip pin map the emulators reproduce

The FPGA build keeps the chip's pin functions exactly, so one cable set serves E1, E2 and silicon. The Pico tag (P1/P2) reproduces a subset of them on its own GPIOs. The pin functions come from `info.yaml` and `src/nfc_top.v` at 1635ba4.

| Pin | Function (2x2) | E1 / S1 emulation | E2 / S3 RF | S2 hybrid |
| --- | --- | --- | --- | --- |
| clk | core clock in emulation mode | Pico GP11, 13.64 MHz | unused (tie low) | unused |
| rst\_n | async reset, sync release (needs 2 core-clock edges) | host-driven | host-driven; field must be on to release | host-driven |
| ui\[0\] MODE | 0 = RF, 1 = emulation; change only in reset | 1 | 0 | 0 |
| ui\[1\] PAUSE\_IN | 1 = carrier off | Pico GP12 (pause level) | unused (tie low) | Pico GP3 (Pico pause detector) |
| ui\[3:2\] FDT\_TRIM | takes 0–3 cycles off the reply delay | 00 | 00 | 00 |
| ui\[7:4\] UID\_CFG | low nibble of UID6 | 0101 (test strap) | any | any |
| uio\[0\] HYBRID | 1 = AFE clock + pause from ui\[1\] | 0 | 0 | 1 |
| uio\[1\] AFE\_SEL | 0 = transistor-level AFE, 1 = std-cell AFE | x | 0 or 1 | 0 or 1 |
| uio\[4:2\] TM\_SEL | analog test mux: 0 off, 1 vt, 2 vcm, 3 nb, 4 pb, 5 a2p, 6 hp, 7 std-cell vt | 0 | 0, or 1–7 while probing | 0 |
| uio\[5\] TM\_BYP | 0 = through the unity-gain buffer, 1 = direct | 0 | 0 | 0 |
| ua\[0\] RF\_IN | antenna tap, AC-coupled on chip; keep ≤ 0.9 V pk around 0.9 V | open | E2 TAP | E2 TAP |
| ua\[1\] TEST | test-mux output, Hi-Z when TM\_SEL = 0 | open | scope (10× probe) | open |
| uo\[0\] LM\_OUT | gate of the external LM MOSFET | Pico GP13 (LM sense) | E2 J1.3 → Q1, and Pico GP13 | E2 J1.3 and Pico GP13 |
| uo\[1\] CLK\_MON | core clock / 2 | LA | LA | LA |
| uo\[2\] PAUSE\_MON | selected AFE's pause output, unsynchronised | LA | LA | LA |
| uo\[3\] / uo\[4\] | RX\_OK / RX\_BAD, toggle per frame | LA | LA | LA |
| uo\[7:5\] STATE | 0 IDLE, 1 READY1, 2 READY2, 3 ACTIVE, 4 HALT | LA | LA | LA |

All digital pins are 3.3 V CMOS on the TT demo board, on the Pico 2 W and on the iCEBreaker, so they connect directly. Add 100 Ω series resistors at the source end of clk, ui\[1\] and uo\[0\]. They damp ringing on jumper wires, which matters most on the 13.64 MHz clock. The ua pins are 1.8 V-domain analog pins. The TT path to them is specified at under 500 Ω, under 5 pF and 4 mA maximum ([TT analog specs](https://tinytapeout.com/specs/analog/)). Never drive them from a 3.3 V source.

## Bench architecture

The reader's field lands on one E2 board. Its squared carrier (CARRIER\_IN) feeds the Pico tag or the FPGA. Its TAP feeds the chip's ua\[0\]. The LM\_OUT of whichever tag is under test drives the same Q1 switch.

&#91;embedded content: bench architecture · E2 board, three tags under test, Pico reader\]

The Pico reader drives the FPGA (E1) and the chip (S1) through clk / ui\[1\] / uo\[0\]. In S2 and S3 it acts as the pause source and sniffer instead. The host PC talks to both Picos and the iCEBreaker's UART.

## E2 analog front-end board: circuit

The E2 board is the discrete stand-in for the chip's antenna network and AFE. It is also the silicon bring-up board. The circuit below is the KiCad schematic `hw/e2_bench/e2_bench_afe.kicad_sch`, read from its exported netlist (26 Nov, Eeschema 10.0.3). It needs three fixes before it is built, listed after the netlist.

### Netlist as drawn (26 Nov)

| Net | Connects | Role |
| --- | --- | --- |
| TANK | L1.1, C1.1, C2.1, R1.1, D1.2, R2.1, C3.1 | parallel resonant tank, top node |
| GND | L1.2, C1.2, C2.2, R1.2, D1.1, Q1.S, Q2.S, C4.2, R10.2, D2.3, R7.2, R8.2, U1.3, U2.3, C11.2, C12.2, J1.5 | tank bottom and logic ground (one node) |
| TAP | C3.2, C4.1, R9.2, R10.1, D2.1 (common), R4.1, C5.1 | capacitive tap = the node that goes to ua\[0\] |
| +1V8 | R9.1, D2.2 | tap bias top and upper clamp; no source on the sheet |
| AMP\_IN | C5.2, R3.1, U1.2 | self-biased inverter input |
| AMP\_OUT | U1.4, R3.2, U2.2 | inverter output into the Schmitt |
| CARRIER\_IN | U2.4 → J1.2 | squared carrier to the Pico GP2 / FPGA |
| LM\_OUT | J1.3 → R5 → Q1.G (R7 pull-down) | external LM gate drive (chip uo\[0\]) |
| Q1 drain | Q1.D → R2 → TANK | 150 Ω load across the tank |
| LM\_ONCHIP | J1.4 → R6 → Q2.G (R8 pull-down); Q2.D → R4 575 Ω → TAP | 1x2 on-chip-switch equivalent, obsolete for the 2x2 chip |
| +3V3 | J1.1, U1.5, U2.5, C11.1, C12.1 | logic supply from the emulator |

J1 is a 5-pin header: 1 = +3V3, 2 = CARRIER\_IN, 3 = LM\_OUT, 4 = LM\_ONCHIP, 5 = GND.

### Component values and why

| Ref | Value | Function | Design value |
| --- | --- | --- | --- |
| L1 | 1.3 µH, 40 × 40 mm, 4 turns, 0.5 mm enamelled wire | tag antenna | X\_L = 2π · 13.56 MHz · 1.3 µH = 110.8 Ω; EMF ≈ 0.773 V per A/m (system model) |
| C1 | 82 pF C0G/NP0 | main tuning | tank needs C\_tot = 1 / (ω²L) = 106 pF |
| C2 | 5–30 pF trimmer | fine tuning | covers C3 series (9.1 pF), coil self-capacitance, Q1 and D1 capacitance |
| R1 | 1.1 kΩ (Q ≈ 10), 1.3 kΩ (Q ≈ 12), or open | Q setting | Q = R1 / X\_L: 1.1 k → 9.9, 1.3 k → 11.7. Reader and chip loading lower it further |
| D1 | bidirectional TVS, about 6 V | tank clamp at strong field (7.5 A/m → 5.8 V EMF × Q) | see fix 2 |
| C3 / C4 | 10 pF / 100 pF C0G | capacitive tap | ratio C3 / (C3 + C4 + C\_pin + C\_D2) ≈ 10 / 125.6 = 1 : 12.6 |
| R9 / R10 | 100 kΩ / 100 kΩ | tap bias to 0.9 V | Thévenin 50 kΩ × 125 pF = 6.3 µs, so the bias barely moves during a 2–3 µs pause |
| D2 | BAT54S | clamps TAP to −0.3 … +2.1 V | protects ua\[0\]; its C\_j (≈ 2 × 5 pF at 0.9 V) is part of the tap ratio |
| C5 / R3 / U1 | 1 nF / 1 MΩ / 74LVC1GU04 | AC-coupled, self-biased unbuffered inverter = linear preamp at VCC/2 | R3 · C5 = 1 ms bias hold, so the bias does not drift during pauses |
| U2 | 74LVC1G14 | Schmitt squarer (output to CARRIER\_IN) | a self-biased Schmitt alone would oscillate, so U1 comes first |
| Q1 / R2 / R5 / R7 | BSS138 / 150 Ω / 100 Ω / 100 kΩ | external load modulation from uo\[0\] | R2 + R\_on as in the full-chip run (7.7 % modulation at 1.5 A/m); R7 holds LM off while the driver is unpowered |
| Q2 / R4 / R6 / R8 | BSS138 / 575 Ω / 100 Ω / 100 kΩ | 1x2 on-chip-LM equivalent | DNP for the 2x2 chip (see fix 3) |
| C11, C12 | 100 nF X7R | U1, U2 decoupling, at the supply pins |  |

Ring-down sets the pause-detect timing. The tank envelope decays with τ = Q / (π f0): 235 ns at Q = 10 and 282 ns at Q = 12. From the 474 mV pk tap swing to about 15 mV takes ln(31.6) · τ = 0.81 µs (Q = 10) or 0.97 µs (Q = 12), plus the reader's own fall time. That is why the analog AFE detects a pause only about 1.4–1.6 µs into the shortest 2.06 µs ISO pause, keeping a 0.42–0.69 µs post-layout margin. Emulator settings must reproduce that window, not the 1x2 std-cell 150–300 ns window.

### Fixes needed before building

1. **Q1 body diode loads the tank on every negative half-cycle.** The tank swings symmetrically about GND. Q1's source is at GND, so when TANK falls below about −0.6 V, current flows through Q1's body diode and R2, even with LM off. At 1.5 A/m the tank swings about 6 V pk (tap 474 mV × 12.6), so the 150 Ω load stays on for half of every cycle. That flattens the modulation depth and clips the field seen by the tap. The system model used an ideal bidirectional switch (`Glm` in `analog/fullchip/sysnet.py`), so the simulation does not show this. Fix: add a Schottky D3 (BAT54) in series, anode to R2 and cathode to Q1.D. LM then loads only the positive half-cycles. Start with R2 = 150 Ω and measure the depth. Step down to 100 Ω or 68 Ω to approach the simulated 7.7 % (half-wave loading gives roughly half the conductance).
2. **D1 capacitance must be small.** An SMAJ/SMBJ-class TVS has hundreds to thousands of pF and would swamp the 106 pF tank. Use a bidirectional low-capacitance ESD/TVS device with C\_j ≤ 5 pF and about 6 V breakdown; check C\_j in its datasheet. Otherwise use two anti-parallel strings of small-signal Schottky diodes. Re-trim C2 after fitting D1. The clamp knee also sets the tap swing. In the full-chip model the tank already sits at the 6 V clamp at 1.5 A/m: 11.6 V unloaded, pulled down by loading. The tap amplitude is then about V\_clamp / 12.6 = 0.47 V. A soft or low knee, such as a short diode string, lowers it one for one. Keep the knee at 5.5–6.5 V, or use 9–10 1N4148 per direction if strings are used.
3. **+1V8 has no source, and the clamp must track the chip supply.** For E2 (no chip), add U3, a 3.3 V → 1.8 V LDO with 1 µF in and out, feeding R9 and D2.2. For silicon (S1–S3), feed +1V8 from the demo board's 1.8 V chip rail through a jumper instead. If the clamp rail stays at 1.8 V while the chip is unpowered, the tap back-powers ua\[0\] through its ESD diodes. For the 2x2 chip, leave Q2 / R4 unfitted: R4 + Q2's drain capacitance load the tap and change its ratio.

Add two connectors for silicon work:

- J2, TAP + GND, to the breakout's ua\[0\] (u.fl to the TT breakout, or a short 2-pin twisted pair);
- J3, a GND loop for the scope probe next to TAP.

Keep the TAP-to-ua\[0\] lead under 5 cm. Every pF there shifts the tap ratio (about 1 % per pF).

## MCU emulation: Raspberry Pi Pico 2 W

The Pico can't run the Verilog, but its PIO follows the carrier edge by edge. Its C port of `nfc_rx` / `nfc_core` / `nfc_tx` matched the RTL bit-exactly on 1200 random frames. So the Pico answers with the chip's FDT, 1172 / 1236 carrier cycles. The firmware is in `pico/` (pico-sdk 2.1.1, prebuilt `tiny_nfc_pico.uf2`, version 1.0). The Pico has three roles: the tag (P1, P2), the reader that drives the FPGA or the chip in emulation mode (E1, S1), and the pause source and sniffer for the chip in hybrid and RF mode (S2, S3).

### Pico wiring per stage

The header numbers are Pico 2 W pins. All levels are 3.3 V. RP2350 erratum E9 rules out internal pulls, so GP2 and GP13 must never float during a test.

| GPIO (pin) | Dir | Function | P1 loopback | P2 RF tag | E1 / S1 emulation | S2 hybrid | S3 RF sniffer |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GP2 (4) | in | tag carrier input | ← GP10 | ← E2 J1.2 | – | ← E2 J1.2 | ← E2 J1.2 |
| GP3 (5) | out | tag pause from the PIO missing-pulse detector | LA | LA | – | → chip ui\[1\] | LA |
| GP4 (6) | out | tag LM | → GP13 | → E2 J1.3 (Q1) | – | not connected | not connected |
| GP5 (7) | out | 1x2 on-chip-like LM (Q2) | – | not used for the 2x2 | – | – | – |
| GP6 / GP7 (9 / 10) | out | RX\_OK / RX\_BAD toggles of the Pico tag | LA | LA | – | LA (compare with chip uo\[3\] / uo\[4\]) | LA |
| GP10 (14) | out | reader gated carrier, 13.64 MHz | → GP2 | – | – | – | – |
| GP11 (15) | out | reader free-running clock | – | – | → TT clk / FPGA EXT\_CLK | – | – |
| GP12 (16) | out | reader pause level | – | – | → TT ui\[1\] / FPGA PAUSE\_IN | – | – |
| GP13 (17) | in | LM sense | ← GP4 | – | ← chip / FPGA uo\[0\] | ← chip uo\[0\] | ← chip uo\[0\] |
| GND (3, 8, 18) |  | common ground, one wire per signal group | ✓ | ✓ | ✓ | ✓ | ✓ |
| 3V3(OUT) (36) |  | E2 logic supply → J1.1 | – | ✓ | – | ✓ | ✓ |

In S2 and S3 the chip drives Q1 through J1.3. GP4 must then stay off that net: two drivers on Q1's gate would fight. Wire J1.3 to the chip's uo\[0\] only, and tee uo\[0\] into GP13.

### PIO and timing budget

| Block | Program | Timing |
| --- | --- | --- |
| PIO0 SM0 `nfc_tag_rx` | missing-pulse detector + carrier-edge counter | polls GP2 every 2 clk = 13.3 ns at 150 MHz; pause after `mpd` polls with no edge (1–31, default 16 = 213 ns); the first rising edge ends the pause and pushes the edge count |
| PIO0 SM1 `nfc_tag_tx` | carrier-synchronous LM | starts at IRQ 1 = edge N + 1 = 1171 after the last pause end; one slot per 8 carrier rising edges = 847.5 kHz subcarrier |
| core 1 | C port: Miller decode (thresholds 40 / 130 / 194), EOF after 25 µs without a pause, CRC\_A, ISO 14443-3A states, Type 2 memory | reply queued about 30 µs after the last pause end; the FDT point is at 86.4 µs; a reply not queued by 78 µs is dropped and counted `late` |
| PIO1 SM0 `nfc_reader` | reader: carrier, clock, pause level, LM sample | 11 clk per carrier period = 13.636 MHz (6 high / 5 low); one TX bit and one LM sample per period through two 16 KB DMA rings (9.6 ms each) |
| core 0 | USB-CDC host link, reader control, frame log | 115 200 Bd equivalent |

The tag programs fill 30 of PIO0's 32 instruction slots. PIO2 is free for the additions below.

### Firmware changes for the 2x2 chip

- [ ] Default `rw=12`, `cc=rw`. The chip ships RW\_PAGES = 12 (pages 4–15, 48 bytes); firmware 1.0 still defaults to 2.
- [ ] Replace `lm=onchip` with `lm=off`: the tag decodes and logs but never drives GP4. That is the mode for S2 and S3, where the chip answers.
- [ ] Extend `mpd` to 8 bits with a delay loop on PIO2 (up to about 3.4 µs in 13.3 ns steps). Today's maximum, 31 polls = 413 ns, can't reproduce the analog AFE's detect point at about 1.4–1.6 µs into the pause. Detection still happens before the pause ends, so decoding is unaffected, but EMU-9's margin sweep needs the full range.
- [ ] Add a reply sniffer on PIO2: on each GP2 carrier edge, sample GP13 (chip uo\[0\]), then run the Manchester decoder from the reader code. In S3 the Pico then logs each reader command and the chip's digital reply side by side, with FDT in carrier cycles.
- [ ] Add `cfg pause_out=gp3` for S2. GP3 already carries the PIO pause; this only documents and enables it as the chip's hybrid pause source. Release latency is 13–27 ns plus pad delay, well inside one 73.7 ns carrier cycle.

Re-run `bash sim/run_all.sh` (PIO simulator + C-port tests) after each change. Only then flash.

### Optional: bench reader coil driven by the Pico

A PN532 fixes its own field and pause shape. For repeatable Q and pause-window sweeps, the Pico can make the field itself. GP10 drives a 74LVC2G34 (both buffers in parallel), then 33 Ω, then a series-tuned reader coil (a second 40 × 40 mm, 1.3 µH coil with about 106 pF in series, trimmed). That gives a field with 28–41-cycle pauses (`cfg pl=`). The tag's reply is read digitally from GP13 (uo\[0\]), not from the field. This mode proves the clock-recovery and pause path at a known pause shape. Calibrate the field from the tag tank amplitude with LM off: H ≈ V\_tank,pk / (0.773 V per A/m × Q\_loaded). Set the coil spacing for 1.5 A/m (weakest ISO field) and 7.5 A/m (strongest).

## FPGA emulation: iCEBreaker (iCE40UP5K-SG48)

The FPGA build runs the tapeout top level `src/nfc_top.v`, together with `nfc_core.v`, `nfc_rx.v` and `nfc_tx.v`, all byte-identical (EMU-1). Only the three hard or cell-level parts are swapped for FPGA models: the two AFE macros and the sky130 mux2 cells. So the mode muxes, reset synchroniser, debug outputs and pin functions are the silicon's own.

The 19 Nov plan had an on-FPGA reader BFM. This plan drops it: the Pico's P3 reader, already PIO-simulated and later used on silicon, drives the FPGA through the chip's emulation-mode pins. The FPGA work then shrinks to a wrapper, the models and a UART config port. Pico and FPGA also check each other before silicon arrives. `emu/` does not exist yet; this section is its specification.

### Files

| File | Content |
| --- | --- |
| `emu/rtl/emu_top.v` | pins, UART config register (ui / uio values, reset), LEDs; instantiates `tt_um_rakesh_tiny_nfc` |
| `emu/rtl/emu_cells.v` | FPGA models: `sky130_fd_sc_hd__mux2_2` (X = S ? A1 : A0), `nfc_afe_ana` and `nfc_afe` stubs, `emu_mpd` |
| `emu/rtl/uart.v` | 115 200 Bd 8N1 receiver and transmitter on the 12 MHz clock |
| `emu/icebreaker.pcf`, `emu/clocks.py`, `emu/Makefile` | constraints, clock constraints for nextpnr, `make e1` / `make e2` / `make prog` / `make sha` |
| `emu/sim/` | cocotb: `test/test_top.py` sessions run against `emu_top` with yosys's iCE40 cell models |

Do not read `src/nfc_afe.v` (std-cell AFE, sky130 cells) or `src/nfc_afe_ana.v` (blackbox) into the FPGA build. `emu_cells.v` supplies those modules.

### AFE models and the digital pause detector

- **Clock.** Both stubs pass `rf_in` (ua\[0\] = the FPGA pin fed by the E2 comparator) straight to `clk_out`. As on silicon, the core clock stops during every pause.
- **Pause.** The `nfc_afe_ana` stub holds the UP5K's one `SB_HFOSC` (48 MHz, 20.8 ns ticks) and `emu_mpd`. It drives the analog-AFE pause on `pause_out`. It drives the std-cell-AFE pause onto `tm_ext`. In `nfc_top.v` that net runs to the `nfc_afe` stub's `vt_mon`, which that stub returns as its `pause_out`. `nfc_top.v` stays untouched, and AFE\_SEL (uio\[1\]) picks between the two as on silicon.
- **Window presets via TM\_SEL.** The FPGA test mux has no analog job, so its uio\[4:2\] select picks the detect delay after the last comparator edge. This meaning is emulation-only; on silicon TM\_SEL only routes the test mux.

| uio\[4:2\] | Delay after last edge | Ticks at 48 MHz | Emulates |
| --- | --- | --- | --- |
| 0 | analog stub 1.25 µs / std-cell stub 230 ns | 60 / 11 | default for the selected AFE |
| 1 | 150 ns | 7 | std-cell AFE, fast corner |
| 2 | 230 ns | 11 | std-cell AFE, typical |
| 3 | 300 ns | 14 | std-cell AFE, slow corner |
| 4 | 0.60 µs | 29 | early detect (strong margin) |
| 5 | 0.90 µs | 43 |  |
| 6 | 1.25 µs | 60 | analog AFE, typical (to calibrate) |
| 7 | 1.60 µs | 77 | analog AFE, late detect (thin margin) |

The E2 comparator stops toggling earlier in a ring-down than the analog AFE does: it needs more amplitude than the AFE's about 9 mV sensitivity. Calibrate preset 6 on the bench, not from the table. With a PN532 field, set it so that PAUSE\_MON (uo\[2\]) asserts as far after the reader's pause start as the post-layout runs put the analog AFE (about 1.4–1.6 µs). Also measure each preset once on the LA, because the `SB_HFOSC` tolerance is wide (see the iCE40 UltraPlus datasheet).

The release must be fast, as on chip (0.8–3.8 ns post-layout). A synchronised release would come 2–3 ticks late (42–63 ns) and shift every pause end, and so the FDT, by one carrier cycle. `emu_mpd` therefore sets the flag in the 48 MHz domain and clears it combinationally on the first carrier edge:

```verilog
module emu_mpd #(parameter W = 8) (input clk48, input car, input [W-1:0] n, output pause);
    reg [2:0] s;  always @(posedge clk48) s <= {s[1:0], car};   // carrier into the 48 MHz domain
    wire edge48 = s[1] & ~s[2];
    reg tg = 1'b0; always @(posedge car) tg <= ~tg;               // toggles on every carrier rising edge
    reg [1:0] tgs; always @(posedge clk48) tgs <= {tgs[0], tg};
    reg [W-1:0] cnt; reg set = 1'b0, tg_set = 1'b0;
    always @(posedge clk48) begin
        if (edge48) cnt <= 0; else if (~&cnt) cnt <= cnt + 1'b1;
        if (!set && !edge48 && cnt >= n) begin set <= 1'b1; tg_set <= tgs[1]; end
        else if (set && tgs[1] != tg_set) set <= 1'b0;            // tidy-up after the fast release
    end
    assign pause = set & (tg == tg_set);   // falls a LUT delay after the first new carrier edge
endmodule
```

`pause` feeds the core's asynchronous `pflag` set, so it must be glitch-free. It is: only one input of the AND changes at a time. `set` rises while `tg` is stable (no edge for n ≥ 7 ticks); `tg` flips while `set` = 1; `set` falls after `pause` is already low. With no field, `pause` stays high, exactly like the chip's detector.

### Clocks and timing

| Clock | Source | Frequency | Constraint |
| --- | --- | --- | --- |
| `clk12` | 12 MHz oscillator, pin 35 | 12 MHz | UART, config register, LED stretchers |
| `clk48` | `SB_HFOSC`, CLKHF\_DIV = 0b00 | 48 MHz nominal | `emu_mpd` |
| `core_clk` | E1: EXT\_CLK (Pico GP11); E2: carrier pin; through the mux2 LUT models | 13.56–13.64 MHz, stops in pauses | constrain at 20 MHz (50 ns), as in ASIC sign-off; nextpnr promotes it to a global buffer |
| `car` (`tg` flop) | carrier pin | 13.56 MHz | in `emu_mpd` only |

All crossings into `clk12` (uo\[7:0\] for LEDs and read-back) pass 2-flop synchronisers and are display-only. The UART-set ui / uio values are static and change only while rst\_n is low, the same rule as on silicon.

### iCEBreaker pin constraints (`emu/icebreaker.pcf`)

The FPGA pin numbers are from the iCEBreaker board constraint file ([icebreaker.pcf](https://bio.cba.mit.edu/pub/ring/-/blame/master/GPIO/iCE40/icebreaker.pcf)). PMOD1A carries the E2 / Pico signal set. Its pins 5 / 11 are GND and 6 / 12 are 3.3 V, which also feed E2 J1.1 / J1.5.

| Signal | Chip pin | FPGA pin | Board | Connects to |
| --- | --- | --- | --- | --- |
| CARRIER\_IN | ua\[0\] | 4 | P1A1 | E2 J1.2 |
| LM\_OUT | uo\[0\] | 2 | P1A2 | E2 J1.3 (Q1) |
| EXT\_CLK | clk | 47 | P1A3 | Pico GP11 (E1) |
| PAUSE\_IN | ui\[1\] | 45 | P1A4 | Pico GP12 (E1) or GP3 (E2 hybrid) |
| CLK\_MON | uo\[1\] | 3 | P1A7 | LA |
| PAUSE\_MON | uo\[2\] | 48 | P1A8 | LA |
| RX\_OK | uo\[3\] | 46 | P1A9 | LA |
| RX\_BAD | uo\[4\] | 44 | P1A10 | LA |
| STATE\[2:0\] | uo\[7:5\] | 34, 38, 43 | P1B3, P1B2, P1B1 | LA |
| LM\_SENSE | uo\[0\] copy | 31 | P1B4 | Pico GP13, kept off the E2 cable |
| RST\_MON | internal reset after its synchroniser | 36 | P1B8 | LA trigger |
| UART RX / TX | – | 6 / 9 | FTDI channel B | host, 115 200 Bd |
| BTN\_N | rst\_n (manual) | 10 | user button |  |
| LEDR\_N / LEDG\_N | – | 11 / 37 | on board | no carrier / heartbeat |
| LED1…LED5 | – | 26, 27, 25, 23, 21 | PMOD2 snap-off | field present, ACTIVE, RX\_OK (stretched), RX\_BAD (stretched), HALT |

The UART port takes three commands: `S <ui> <uio>` sets the static pins and holds reset; `R` releases reset; `?` returns uo\[7:0\], the field flag and the RX\_OK / RX\_BAD counts. E1 uses `S 51 00`: MODE = 1, FDT\_TRIM = 0, UID\_CFG = 5. E2 uses `S 50 00` (RF mode, analog-AFE model) or `S 50 01` (HYBRID).

### Build

```
yosys -p "read_verilog src/nfc_top.v src/nfc_core.v src/nfc_rx.v src/nfc_tx.v \
          emu/rtl/emu_cells.v emu/rtl/uart.v emu/rtl/emu_top.v; \
          synth_ice40 -top emu_top -json build/emu.json"
nextpnr-ice40 --up5k --package sg48 --pcf emu/icebreaker.pcf --pre-pack emu/clocks.py \
          --json build/emu.json --asc build/emu.asc
icepack build/emu.asc build/emu.bin
iceprog build/emu.bin          # or: openFPGALoader -b icebreaker build/emu.bin
sha256sum src/nfc_top.v src/nfc_core.v src/nfc_rx.v src/nfc_tx.v > build/rtl.sha256   # EMU-1, against 1635ba4
```

The tools are yosys, nextpnr-ice40 and icepack: in the IIC-OSIC-TOOLS container, from `pip install yowasp-yosys yowasp-nextpnr-ice40`, or from the OSS CAD Suite on Windows for `iceprog`. Expected size, an estimate until nextpnr reports it: the core with 48 bytes of flop memory is about 1 600–2 200 LUT4, and UART, config and LEDs add about 200. That is roughly 40–45 % of the 5 280 LUTs, inside EMU-2's 80 % limit.

## Reader and reference tags on hand (received 26 Nov)

The RC522 module becomes the bench reader, in place of the PN532 in the 19 Nov plan. The NTAG213 stickers are known-good Type 2 tags that every reader and phone is checked against first.

| Item | What it is | Role on the bench |
| --- | --- | --- |
| ApTechDeals RFID kit AP-R11A031 | MFRC522 reader module, 13.56 MHz, 3.3 V, 13–26 mA (seller data, about 2 cm range), plus an S50 card and key fob | reader for P2, E2, S2, S3 (test T11); pause-width, gain and drive sweeps |
| NTAG213 wet-inlay stickers, 25 mm, 60 pcs | NFC Forum Type 2 tag: ATQA 00 44, SAK 00, 7-byte UID, the same identity class as tiny\_nfc | golden reference (T0), phone command sequences, range reference |
| S50 card / fob | MIFARE Classic 1K (SAK 08), not Type 2 | only for checking that the RC522 works |

### RC522 wiring to the Pico 2 W

The RC522 uses hardware SPI0 on pins the NFC firmware leaves free (it uses GP2–GP7 and GP10–GP13). In P2, Pico core 0 can then run the RC522 while core 1 is the tag. The reader command, the tag's decode and the frame log share one time base. In S2 and S3, the RC522 talks to the chip while the same Pico sniffs.

| RC522 pin | Pico 2 W | Pin |
| --- | --- | --- |
| SDA (SS) | GP17 (SPI0 CSn) | 22 |
| SCK | GP18 (SPI0 SCK) | 24 |
| MOSI | GP19 (SPI0 TX) | 25 |
| MISO | GP16 (SPI0 RX) | 21 |
| IRQ | GP21 (optional) | 27 |
| RST | GP20 | 26 |
| GND | GND | 23 |
| 3.3V | 3V3(OUT) | 36 |

Run SPI at 4 MHz to start; jumpers at 10 MHz ring. The `rd` commands in `host.py` are a firmware addition: `rd reqa`, `rd read <page>`, `rd raw <hex>`, `rd cfg modwidth= gain= drive=`. If you have a spare MCU board, a first read with the stock Arduino MFRC522 library gives a check independent of the bench firmware.

### RC522 settings that serve as test knobs

Check each register's exact formula and reset value in the NXP MFRC522 datasheet before relying on it.

- **TxASKReg, Force100ASK.** This must be set; the common library sets it at init. Without it the reader sends 10 % ASK, and neither the chip nor the emulators see pauses.
- **ModWidthReg.** It sets the Miller pause width in carrier periods, which gives a real-RF version of T10's 28–41-cycle pause sweep.
- **RFCfgReg, RxGain (18–48 dB).** Lower it in steps until replies fail, for tiny\_nfc and an NTAG213 at the same spot. The gap between them is a reader-side measure of LM strength for T17.
- **CWGsPReg / ModGsPReg.** These set the driver strength: a rough weak-field sweep. Convert it to A/m with the E2 tank amplitude (LM off): H ≈ V\_tank,pk / (0.773 V per A/m × Q\_loaded).
- **VersionReg.** Read it at start-up and log it. Many low-cost RC522 boards carry clone chips, and the value tells you which part you have.

The RC522's small antenna also makes it the first reader to answer the open bench item from the 26 Nov reference: "measure real reader fall times." Put the scope on E2 TAP and read the ring-down at each pause against the 235 / 282 ns tank τ.

### NTAG213 reference tags

- **Golden reference (T0).** Before you test tiny\_nfc on any reader or phone, read an NTAG213 at the same spot. If the sticker fails, look at the reader set-up, not the emulator.
- **Command sequences without a working tag.** Place an NTAG213 in the field with the E2 board nearby, Q1 off, and the Pico in `monitor --reader-off`. The Pico decodes every command the reader or phone sends to a real Type 2 tag. NTAG213 supports GET\_VERSION, READ\_SIG and FAST\_READ, which tiny\_nfc does not. Comparing that log with the tiny\_nfc log (T14) shows where a phone takes a different path. Keep the E2 coil at the edge of the field, because it loads the field.
- **Side-by-side behaviour.** With NFC Tools, write https://tinytapeout.com onto two or three stickers, the same URI as the chip's default image. Leave the rest blank. Phones will report a different capacity, which is expected: NTAG213 holds 144 user bytes against tiny\_nfc's 48.
- **Never lock a reference sticker.** Leave its lock bits clear and its password off; NTAG213 lock bits are one-time programmable.
- **Range reference.** Record the NTAG213's 25 mm inlay and the E2 board's 40 × 40 mm coil at the same reader, phone and position (T15).

## Silicon on the bench: stages S1–S3

When the chips arrive, the same E2 board, Pico and scripts move to the TT demo board. They step from the safest configuration to the full on-chip path. Each stage isolates one part of the chip, so a failure points to one block.

| Stage | Chip mode (ui / uio) | Clock | Pause | Reply read by | What a pass proves |
| --- | --- | --- | --- | --- | --- |
| S1 emulation | MODE = 1: ui = 0x51, uio = 0x00 | Pico GP11 → clk | Pico GP12 → ui\[1\] | Pico GP13 ← uo\[0\] (`host.py p3`) | the hardened digital core, memory, FDT, pads; no AFE involved |
| S2 hybrid | MODE = 0, HYBRID = 1: ui = 0x50, uio = 0x01 (analog AFE) or 0x03 (std-cell AFE) | on-chip AFE clock from ua\[0\] | Pico GP3 (PIO detector on E2 CARRIER\_IN) → ui\[1\] | PN532 / phone over RF; Pico sniffer on GP13 | clock recovery of the selected AFE in a real field, with the pause path bypassed |
| S3 RF | MODE = 0: ui = 0x50, uio = 0x00 (analog) or 0x02 (std-cell) | on-chip AFE clock | on-chip pause detector | PN532 / phones; Pico sniffer | the full chip, both AFEs |

S2 is also the fallback product mode. If the on-chip pause detector misbehaves on silicon, the chip still works as a tag with an external pause.

### Demo-board set-up

- **Pin ownership first.** The demo board's RP2350 normally drives clk, rst\_n and ui\_in. Before you connect the Pico to clk or ui\[1\], set those RP2350 pins to inputs (Hi-Z) from the demo board's MicroPython. Use it to set only the static pins (MODE, FDT\_TRIM, UID\_CFG, uio\[5:0\]) and rst\_n. Never have two drivers on one pin. Check the exact method in the demo-board documentation for the board revision that ships with TTSKY26e.
- **Analog pins.** Take ua\[0\] and ua\[1\] from the breakout's analog connectors (u.fl on the TT breakout PCB) or the demo board's analog header. Run TAP → ua\[0\] on the shortest lead possible.
- **Clamp rail.** Move the E2 +1V8 jumper from the on-board LDO to the demo board's 1.8 V chip rail, so the BAT54S clamp can never sit above an unpowered chip.
- **Reset in RF mode.** rst\_n releases through a 2-flop synchroniser on the core clock. In S2 and S3, turn the field on before releasing reset: two carrier edges are needed.

### Test-mux measurements (S3)

Set uio\[4:2\] = 1–7 with the field on and LM off, then read ua\[1\] with a 10× probe or a DMM.

- The buffer covers about 0.42–1.49 V at tt / 1.8 V. It settles in 0.4–0.9 µs into 500 Ω + 15 pF and adds 16 µA while on.
- For exact DC bias values, use the bypass (uio\[5\] = 1). The buffer's offset is −1 ± 7 mV at tt but −39 mV at ss / 1.62 V near the top of its range.
- With vt selected (TM\_SEL = 1) and the buffer on, pause detection shifts by about 10 ns. That is harmless, but use TM\_SEL = 0 for the margin and FDT runs.
- Compare the readings with the post-layout operating points in `analog/ana/corners_tmvt.csv`.

## Power, grounding and protection

Everything on the bench is 3.3 V logic powered from the PC's USB. The only 1.8 V node is the tap bias and clamp.

| Rail | Source | Load | Notes |
| --- | --- | --- | --- |
| +3V3 (E2 logic) | Pico 3V3(OUT), pin 36; or iCEBreaker PMOD1A pin 6 | U1 + U2 switching at 13.56 MHz, a few mA | one source at a time: never tie the Pico and iCEBreaker 3.3 V rails together |
| +1V8 (tap bias, clamp) | E2: U3 LDO from +3V3. Silicon: demo-board 1.8 V chip rail via jumper | R9 / R10 divider, 18 µA | the LDO must regulate at no load: MCP1700-1802 or AP2112K-1.8. An AMS1117-1.8 needs about 5 mA minimum load, so add a 330 Ω bleeder if that is the only part available |
| Chip 1.8 V / 3.3 V I/O | TT demo board | chip | from the demo board only |

- **One ground point.** The Pico, iCEBreaker, PN532 and logic analyser all share the PC's USB ground. Bring every board's ground to E2 J1.5 with one wire per cable bundle. The ground of the 13.56 MHz tank (L1.2, C1.2) and the logic ground meet at that point only.
- **Field pickup.** Jumper wires within a few cm of a reader antenna pick up 13.56 MHz. Keep signal jumpers under 10 cm, run each with a ground wire, and keep the Pico and iCEBreaker at least 5 cm from L1. If RX\_BAD counts rise as the reader gets close, suspect pickup on GP2 / CARRIER\_IN before the decoder.
- **Series terminations.** Fit 100 Ω at the driving end of EXT\_CLK / clk, PAUSE\_IN / ui\[1\] and LM\_OUT / uo\[0\], plus R5 / R6 at the MOSFET gates.
- **Analog pin protection.** D2 limits TAP to one Schottky drop outside 0–1.8 V. The TT analog path allows 4 mA, and D2 plus the 10 pF tap source impedance stay well under that. Never probe ua\[0\] or ua\[1\] with a DMM on a current range, or connect any 3.3 V signal to them.
- **Power-up order for silicon.** Demo board (chip supplies) first, then the E2 +1V8 jumper, then the Pico / reader. Power down in reverse order.

## Bill of materials

The E2 board is built on perfboard. The SOT-23 and SOT-23-5 parts go on SOT-to-DIP adapter boards. The second column gives a substitute that is usually easier to find at SP Road; check each one against the requirement column before you buy.

| Ref | Qty | Part | Substitute | Requirement |
| --- | --- | --- | --- | --- |
| L1 | 1 | 0.5 mm (25 SWG) enamelled copper, 4 turns on a 40 × 40 mm card former | 24 SWG | measure 1.3 µH ± 10 % on the LCR meter |
| C1 | 1 | 82 pF C0G / NP0 | 68 pF + 15 pF C0G | C0G only |
| C2 | 1 | 5–30 pF trimmer | 4–20 pF trimmer | low-loss film or ceramic |
| R1 | 2 | 1.1 kΩ and 1.3 kΩ, 1 % | 1.0 k + 100 Ω / 1.2 k + 100 Ω | pluggable (socket strip) for the Q sweep |
| D1 | 1 | bidirectional low-capacitance ESD / TVS, about 6 V | 2 × (9–10 × 1N4148) anti-parallel strings | C\_j ≤ 5 pF, knee 5.5–6.5 V |
| C3 / C4 | 1 / 1 | 10 pF / 100 pF C0G | – | C0G, 5 % |
| R9 / R10 | 2 | 100 kΩ 1 % | – |  |
| D2 | 1 | BAT54S (SOT-23) | 2 × BAT54 | Schottky |
| C5 | 1 | 1 nF C0G | 1 nF X7R |  |
| R3 | 1 | 1 MΩ | – |  |
| U1 | 1 | 74LVC1GU04 (SOT-23-5) | SN74LVCU04A (SOIC-14, unbuffered hex) | must be the unbuffered (U) type |
| U2 | 1 | 74LVC1G14 (SOT-23-5) | 74LVC14A (SOIC-14) | Schmitt, 3.3 V, t\_pd < 6 ns |
| Q1 | 1 | BSS138 (SOT-23) | 2N7002 | V\_GS(th) < 1.5 V for 3.3 V drive |
| D3 (new) | 1 | BAT54 | 1N5819 / any small Schottky | fix 1, in series with R2 |
| R2 | 3 | 150 Ω, 100 Ω, 68 Ω | – | pluggable for the LM-depth sweep |
| R5, R7 | 1, 1 | 100 Ω, 100 kΩ | – |  |
| Q2, R4, R6, R8 | – | not fitted for the 2x2 chip | – |  |
| U3 (new) | 1 | MCP1700-1802 or AP2112K-1.8 + 2 × 1 µF | AMS1117-1.8 + 330 Ω bleeder + 10 µF | fix 3 |
| C11, C12 | 2 | 100 nF X7R | – | at U1 / U2 supply pins |
| J1 | 1 | 5-pin 2.54 mm header | – | +3V3, CARRIER\_IN, LM\_OUT, (LM\_ONCHIP), GND |
| J2, J3 | 1 each | u.fl (or 2-pin header) for TAP; GND probe loop | – | for silicon |
| JP1 | 1 | 3-pin jumper | – | +1V8 source: U3 or demo-board rail |
| – | 3 | 100 Ω series resistors for the cables | – | clk, ui\[1\], uo\[0\] |
| – | 1 | RC522 module (received 26 Nov); PN532 or ACR122U optional as a second reader | – | reader for P2 / E2 / S2 / S3 |
| – | 1 | 74LVC2G34 + 33 Ω + second 1.3 µH coil + 100 pF C0G + trimmer | 74LVC125 | optional Pico bench reader |
| – | 1 set | Dupont jumpers ≤ 10 cm, 12-pin PMOD cable or header, SOT-23 / SOT-23-5 adapters, perfboard | – |  |

You already have a multimeter, LCR meter, oscilloscope and logic analyser. There is no VNA on the list, so tune the tank with the scope instead. Drive a 1-turn loop near L1 from Pico GP10 through 1 kΩ, with the free-running reader carrier. Then trim C2 for the largest TAP amplitude. The Pico carrier is 13.64 MHz, 0.6 % above 13.56 MHz: about 80 kHz against a 1.36 MHz bandwidth at Q = 10, which is negligible. A NanoVNA is a useful extra but not required. The 60 NTAG213 stickers (received 26 Nov) are the reference tags; keep at least 50 unwritten.

## Incremental bring-up with self-checks

The bring-up runs in 17 milestones, M0–M16. Each one adds a single new element to a bench that has already passed every earlier check. A milestone ends with a self-check made of numbers. If a check fails, stop at that milestone: the new element is the first suspect, and everything before it is known good.

Rules for every milestone:

1. **One change at a time.** Change one thing — new hardware, a firmware build, a setting — then run that milestone's self-check before the next change.
   1. **Smoke test first.** Start each bench day, and finish each hardware change, with the M2 loopback (`host.py p1`, 11 / 11). Once silicon is on the bench, start with M14 instead. A smoke-test failure means something regressed; fix that before going on.
2. **Don't tune a failure away.** If a check passes only after a setting moves outside its design value (a wider `mpd`, a longer pause, a lower R2), record it as a finding with the value, not as a pass.
3. **Record each milestone.** Log the firmware git hash or bitstream sha256, the board state (fixes fitted, R1, R2, D1 part) and the measured numbers. Put them in `docs/EMULATION_RESULTS.md` under the milestone ID, with captures named `M<n>_<signal>.png` / `.csv`.
4. **Instruments.** Carrier-rate signals (13.6 MHz, 33–40 ns half-periods) go on the scope. Use the logic analyser only for slower signals: CLK\_MON (6.8 MHz, needs ≥ 30 MS/s), pauses, RX\_OK / RX\_BAD, STATE and the 847 kHz LM envelope.

Only phases A and B can still change silicon before the 30 Nov deadline: they run the phone checks. Phases C and D de-risk bring-up and can follow.

&#91;embedded content: bring-up roadmap · 17 milestones in 4 phases\]

A row is a phase; each box is gated by every box before it. The smoke test is M2 before silicon and M14 after it.

### Phase A: the Pico alone, no RF

**M0: bench baseline.** Needs: nothing.

1. In the IIC-OSIC-TOOLS container, run `bash pico/sim/run_all.sh` and `make -C test` (core, top and C-port tests).
2. Flash `tiny_nfc_pico.uf2` (BOOTSEL), then run `python host.py ports` and `python host.py cmd ping`.
3. Check the scope: probe compensation on its own calibrator, ground spring fitted.
4. Run `git status` in the submission repo and note the hash of what you are about to test.

`test_p1_sim.py` needs `pioasm`, the PIO assembler, to turn the `.pio` files into machine code. Its fallback path, `/home/claude/ext/pioasm_build/pioasm`, does not exist in IIC-OSIC-TOOLS, so build it once under `/foss/designs/ext` (= D:\\MY\\asic\\ext, which survives container restarts) and set `PIOASM` before step 1:

```
cd /foss/designs && mkdir -p ext
git clone --depth 1 -b 2.1.1 https://github.com/raspberrypi/pico-sdk.git ext/pico-sdk
cmake -S ext/pico-sdk/tools/pioasm -B ext/pioasm_build -DCMAKE_BUILD_TYPE=Release
cmake --build ext/pioasm_build -j4
export PIOASM=/foss/designs/ext/pioasm_build/pioasm      # add to ~/.bashrc in the container
$PIOASM --version 2>/dev/null || ls -l $PIOASM
bash tiny_nfc_2026/pico/sim/run_all.sh
```

If the container has no network, copy `tools/pioasm` from the SDK the VS Code Pico extension already installed on Windows (`%USERPROFILE%\.pico-sdk\sdk\2.1.1\tools\pioasm`) to D:\\MY\\asic\\ext\\pioasm-src, then build that folder with the same two cmake lines. The Windows `pioasm.exe` itself won't run in the Linux container.

- **Self-check:** all simulations pass; `pong tiny_nfc_pico 1.0`; the repo is clean at a known hash.
- **If not:** a simulation failure is a tool or environment problem, so fix it before touching hardware. No USB port means the BOOTSEL copy failed or the cable is charge-only.

**M1: PIO signals with nothing connected.** Needs M0.

Before powering, tie the two unused inputs to ground: GP2 (pin 4) → GND (pin 3) and GP13 (pin 17) → GND (pin 18). The RP2350 has no usable pulls (erratum E9), and a floating GP13 feeds noise into the reader's LM samples. With GP13 grounded, the `t` command answers `r none`.

**Bench finding (28 Nov): crosstalk between leads.** With GP10, GP11 and GP12 on adjacent analyser leads, GP12 showed 1-sample spikes, clustered by the sample-clock beat, whenever the reader ran. They disappeared when the GP10 lead was removed: crosstalk between leads, not a signal on the pin. The firmware drives GP12 low between pauses.

The rule follows for every later stage. Keep the carrier and clock wires (GP10, GP11 / EXT\_CLK / TT clk) apart from the pause wire (GP12 / ui\[1\] / PAUSE\_IN), and pair each with its own ground. In E1 and S1, the same coupling into the real ui\[1\] input could be sampled as a pause. Fit the 100 Ω series resistors, and check ui\[1\] at the chip or FPGA pin with the scope (ground spring) before running M11 and M14.

For M1 itself, use analyser channels far apart (for example ch0 = GP10, ch7 = GP12). Trigger on the pattern GP10 = 0, GP11 = 1, GP12 = 1: it occurs only inside a real pause.

1. Run `python host.py cmd "cfg reader=on pl=34"` and send one REQA frame (`t` command, 7 bits 0110010).
2. Scope GP11 (pin 15), GP10 (pin 14) and GP12 (pin 16).

- **Self-check:**
  - GP11 is a 13.636 MHz square wave, 40 ns high / 33 ns low (6 / 5 clocks of 150 MHz);
  - GP10 carries the same carrier with gaps;
  - each gap and its GP12 high pulse are 34 carrier periods long (2.49 µs ± 1 period);
  - the gaps fall on the Miller pattern of REQA.
- **If not:** a wrong frequency means the `clk_sys` or clkdiv setting. A wrong pause length means `pl` is not reaching the PIO ring. No output at all means the pin function is not set to PIO.

**M2: P1 loopback, the daily smoke test.** Needs M1.

1. Jumper GP10 → GP2 and GP4 → GP13, both under 5 cm. The GND pins are already common on the board.
2. Run `run_p1.bat` (or `python host.py p1`).
3. Run `python host.py soak -n 200`, then `python host.py sweep`.

- **Self-check:**
  - 11 / 11 checks pass;
  - FDT is 1172 for frames ending in 0 and 1236 for frames ending in 1;
  - `late = 0`;
  - the soak's FDT histogram is {0} (or {0, ±1});
  - the sweep passes for MPD 6–31 × pause 28 / 34 / 41.
- **If not:** FDT off by exactly ±32 means the TX / RX ring alignment is wrong; report it. FDT off by ±1 means pad delay, so use `--tol 1` and note it. `late > 0` means core 1 is too slow, so check the build type (Release, image in SRAM).

**Bench finding (28 Nov): READ replies dropped as late on firmware 1.0.** P1 on hardware gave 9/11: c06 and c07 failed and the tag counted `late` += 2 per run, the same at `rw=2` and `rw=12`. Instrumented firmware 1.0a-tm measured the end of each frame:

- end-of-frame detection on time, 26 µs;
- reply build slow: 13 µs for ATQA alone, so an 18-byte READ reply overran the 78 µs guard.

The P1 simulator had passed because it models core 1 as a fixed 10 / 45 µs delay, not as the real code. Firmware 1.0b builds the slot words with a 64-bit accumulator (ATQA 8 µs); `sim/test_slots.c` proves it bit-exact against the 1.0 builder. On the bench 1.0b gives:

- P1 11/11, with READ at FDT 1172 / 1236;
- soak 200/200, FDT histogram {0: 1800};
- sweep: MPD 4–31 × pause 28 / 34 / 41 all 11/11;
- `late=0`.

1.0b is now the baseline in `pico/` of both repos. From now on M2 also records `python host.py cmd tm`: the READ line's `total_max` must stay well under 78 µs.

M2 timing on 1.0b (29 Nov, P1 loopback, `host.py cmd tm`):

| Reply | Bits incl. SOF | proc (µs) | det + proc (µs) | Margin to 78 µs |
| --- | --- | --- | --- | --- |
| ACK / NAK | 5 | 4–5 | 30–31 | 47 |
| ATQA | 20 | 8 | 34 | 44 |
| SAK | 28 | 9 | 35 | 43 |
| ACOL | 46 | 11–14 | 40 | 38 |
| READ (16 B + CRC) | 163 | 41 | 67 | 11 |

Detection is a constant 26 µs. Processing is about 3.4 µs + 0.23 µs per reply bit, roughly 35 CPU cycles per bit, which suggests core 1 is stalled by core 0's DMA polling in P1. READ is the longest reply at any `rw`, so 67 µs is the worst case.

Rule from M3 on: READ `total_max` ≤ 60 µs after any firmware change. Planned for 1.1: queue the reply after its first few slot words and finish building while it transmits, and run core 1's time-critical code from scratch RAM. Compare READ `proc` in M7 / M9 (Pico reader off): if it drops well below 41 µs, the core-0 stall is confirmed.

**M3: firmware 1.1 for the 2x2 chip.** Needs M2 on firmware 1.0 as the reference.

1. Make the firmware 1.1 changes listed in the MCU section: `rw=12` / `cc=rw` defaults, `lm=off`, 8-bit `mpd`, GP13 sniffer, `rd` commands for the RC522.
2. Re-run `sim/run_all.sh`, then flash.
3. Repeat M2. Then run `python host.py cmd "t <WRITE page 15>"`, a READ of page 12 (pages 12–15), and `mem`.

- **Self-check:**
  - `cfg` reports `rw=12 cc=rw`;
  - M2 passes unchanged;
  - the page 15 write ACKs and reads back;
  - a page 16 write NAKs;
  - with `lm=off`, GP4 stays low (scope) while the tag still logs frames.
- **If not:** compare against the 1.0 results from M2. A regression comes from the new code, because the bench is unchanged.

**M3 as built: firmware 1.1 (29 Nov), in `pico/fw_test/1.1/`.**

- **In 1.1:**
  - `rw=12` / `cc=rw` defaults;
  - streamed reply, so the critical path no longer grows with reply length;
  - `cfg lm=off`, counted as `quiet=` in `tag`;
  - a `tm reset` fix;
  - RC522 `rd` commands on SPI0, GP16–21;
  - P1 checks that follow the board's `rw` (c08 uses page 16 at `rw=12`).
- **Moved to 1.2,** because they are needed only from M12 and S2 / S3: the 8-bit `mpd`, the GP13 reply sniffer and `pause_out`.
- **Checks before release:**
  - streamed generator bit-exact against the 1.0 builder over 2 000 000 random states;
  - `run_all.sh` rc=0, including a `rw=12` PIO corner and cocotb C port == RTL on 3 × 400 frames.

Bench self-check for 1.1:

1. `ping` → `1.1`, and `cfg` shows `rw=12 cc=rw lm=ext`.
2. Run `tm reset`, then `run_p1.bat`: "P1 loopback (rw=12): 11/11", c08 "out-of-range page 16", `late=0`.
3. In `tm`, every reply kind's `total_max` is about 30–35 µs, READ included and within a few µs of ATQA. It must be ≤ 60 µs.
4. `soak -n 200` gives {0}, and `sweep` is clean.
5. Regression at `cfg rw=2`: 11/11, with c08 on ROM page 10.
6. `cfg lm=off`, then P1: every check fails with no answer (expected). GP4 stays low on the scope, and `tag` counts `quiet`. Then `cfg lm=ext`: 11/11 again.
7. `rd init` with no RC522 connected answers `no-chip` and doesn't hang.

**M3 result (29 Nov): pass on firmware 1.1.**

- `ping` 1.1; `cfg` shows `rw=12 cc=rw lm=ext`.
- P1 at `rw=12`: 11/11, c08 on page 16, `late=0`.
- `tm` `total_max`: READ 47 µs (was 67 µs on 1.0b, margin now 31 µs); ATQA 36, ACOL 38, SAK 36, ACK / NAK 33 µs.
- Soak 200/200, FDT histogram {0: 1800}; sweep: all 15 at 11/11.
- Regression at `rw=2`: 11/11, ROM page 10.
- `lm=off`: nothing answered and `quiet` rose by the 10 suppressed replies. The GP4 → GP13 loopback saw no modulation, so GP4 stayed low. Back to `lm=ext`: 11/11.
- `rd init` with no module: `no-chip`, no hang.

READ is still about 10 µs above ATQA, because setting up the reply packs all 18 bytes before the first word is queued. Packing bytes on the fly is noted for 1.2. 1.1 is now the baseline in `pico/` of both repos.

### Phase B: E2 board, RC522 and the Pico tag in a real field

**M4: E2 board build and DC check.** Needs: the schematic with fixes 1–3, and M3.

1. Before fitting, measure each part on the LCR meter.
2. After assembly, with the board unpowered, buzz every net against the netlist table, fixes included. Confirm that Q2 / R4 are not fitted.
3. Power from Pico 3V3(OUT) with nothing else connected, then measure with the DMM.
4. Leave it on with no reader nearby. Watch CARRIER\_IN on the scope for 60 s and count RX\_OK / RX\_BAD toggles (T21).

- **Self-check, parts:**
  - L1 1.17–1.43 µH;
  - C1 82 pF ± 5 %;
  - D1 ≤ 5 pF;
  - R1 / R2 within 1 %.
- **Self-check, powered:**
  - +3V3 current under 10 mA (U1 runs class-A at its self-bias point);
  - +1V8 1.75–1.85 V;
  - TAP 0.88–0.92 V (the DMM's 10 MΩ loads the 50 kΩ bias by only 0.5 %);
  - AMP\_IN ≈ AMP\_OUT, 1.4–1.9 V;
  - Q1 gate 0 V.
- **Self-check, no field:** CARRIER\_IN static, zero toggles.
- **If not:**
  - TAP far from 0.9 V: suspect D2 leakage or a wrong R9 / R10.
  - AMP\_IN ≠ AMP\_OUT: U1 is the buffered type (04, not U04) or R3 is open.
  - CARRIER\_IN chatters with no field: U1's gain is amplifying noise. Shorten the AMP leads first. If that fails, add 10 MΩ from AMP\_IN to GND to offset the bias a little, and record it.

**M5: tank tuning and Q.** Needs M4.

1. Make a 1-turn pickup / drive loop of 20 mm diameter. Drive it from Pico GP10 through 1 kΩ with `cfg reader=on` and an endless carrier, about 2 cm from L1.
2. On the scope, read TAP (10× probe, ground spring) and trim C2 for maximum amplitude.
3. Send REQA frames and read the ring-down at each pause on TAP: time from 100 % to 37 %. That is τ.
4. Repeat with R1 = 1.3 kΩ and with R1 open.

- **Self-check:**
  - a clear tuning peak inside the trimmer's travel;
  - TAP symmetric about 0.9 V with LM off (no flattened half-cycle: fixes 1 and 2 work);
  - τ 190–280 ns at 1.1 kΩ (≈ 235 ns ⇒ Q = π f0 τ ≈ 10) and 230–330 ns at 1.3 kΩ (≈ 282 ns, Q ≈ 12);
  - CARRIER\_IN a clean 13.64 MHz square wave, 40–60 % duty, stopping during each pause and restarting within one cycle of its end.
- **If not:**
  - Peak at an end of the trimmer: C1 or the coil is off, so change C1 by ±10 pF.
  - One half-cycle flattened: D1 is conducting (knee too low) or D3 is missing.
  - τ much shorter than expected: an extra load. Check the D1 and Q1 leakage, and the drive loop coupling (move the loop away).

**M6: RC522 and the NTAG213 reference (T0).** Needs: M3 firmware with `rd`; independent of the E2 board.

1. Wire the RC522 to SPI0 as in the reader section. Run `rd` init and log VersionReg.
2. Read an NTAG213 sticker 1 cm above the RC522 antenna: `rd reqa`, anticollision, `rd read 0` … `rd read 44`. Repeat 20 times.
3. Hold the E2 board (Q1 off) at the edge of the RC522 field. Use TAP to capture one pause: width, fall time from 90 % to 5 %, and rise time.
4. Step ModWidthReg over three values and capture the pause width each time.

- **Self-check:**
  - VersionReg logged;
  - 20 / 20 NTAG213 reads with UID, ATQA 00 44 and SAK 00;
  - the pause is 100 % ASK (TAP envelope falls to the noise floor);
  - the pause width follows ModWidthReg one carrier period per step;
  - fall time recorded — this closes the 26 Nov open item.
- **If not:**
  - No ATQA from the NTAG213: the reader set-up is wrong (SPI mode 0, RST high, antenna on). Fix it before any tiny\_nfc test.
  - Pauses not reaching zero: Force100ASK is not set.

**M6 result (29 Nov): pass except the pause-shape capture, on firmware 1.1a.**

- **Finding on 1.1.** Single register reads and writes were correct, but back-to-back sequences were not: version EE, TxASK AA, every REQA `coll errreg=8C`. The driver toggled NSS within \~7 ns, below the MFRC522's NSS timing, so the chip merged accesses. 1.1a enforces ≥ 200 ns NSS set-up and hold and ≥ 1 µs NSS high, and adds `rd init [kHz]` and `rd spitest [n]`. The Pico's 13.64 MHz carrier on the M2 jumpers was ruled out: 1.1a passes with it running.
- **Reader.** Clone RC522, VersionReg 82. `spitest` 1000 / 0 errors at 3.95 MHz; TxASK 40; CWGsP / ModGsP reset value 20 (not the NXP 3F), a weaker default drive.
- **No tag.** `rd reqa` → `timeout`.
- **Reference tag (T0).** NTAG213-compatible, UID 53 7D 67 F4 64 00 01 (maker 53, not NXP 04). ATQA 4400, SAK 00; 45 pages with BCC0 and BCC1 correct; CC E1 10 12 00; factory TLVs; AUTH0 = FF.
- **Expected ISO behaviour, not errors:**
  - `rd poll` alternates 10 / 20: a tag in READY goes back to IDLE on a second REQA without answering.
  - The first `rd id` / `rd dump` after another command times out for the same reason.
  - tiny\_nfc answers REQA in every state except HALT, so its logs won't show these silences.
- **Tag regression on 1.1a.** P1 11/11 at `rw=12`, `late=0`, READ 47 µs.
- **Still open:** reader pause width, ModWidthReg steps and fall time, captured with a pickup loop (reader off, jumpers out).
- **Next firmware:** `rd id` / `rd dump` retry once on a timeout; `rd poll` uses HLTA + WUPA.

**M7: E2 board in the RC522 field, sniffer only.** Needs M5 and M6.

1. Pico in `monitor --reader-off`, `lm=off`. E2 CARRIER\_IN → GP2, E2 J1.3 unconnected. RC522 polling REQA every 50 ms, no tag present.
2. Step the E2 coil distance from the RC522 through 0.5, 1, 2 and 3 cm. At each step record the TAP amplitude and the field (H ≈ V\_tank / (0.773 × Q)).
3. Put an NTAG213 in the field next to E2 and let a phone or the RC522 read it. Log the whole sequence (T14 baseline).

- **Self-check:**
  - 100 consecutive REQA decoded OK, RX\_BAD = 0, at every distance where TAP is above about 0.15 V pk;
  - TAP never above 0.9 V pk (D2 must not clip);
  - the NTAG213 sequence decoded command by command, with CRC OK.
- **If not:**
  - RX\_BAD at close range: pause edges too slow for the comparator. Check the M6 fall time and the Pico `mpd`.
  - RX\_BAD at long range: CARRIER\_IN drops out before the pause, so measure where the comparator loses lock.
  - Garbage only when the reader is near the Pico: field pickup on GP2, so re-route the jumpers.

**M8: load-modulation path, static.** Needs M7.

1. Keep the same set-up at the 1 cm position. Connect E2 J1.3 → GP4 and set `lm=ext`.
2. Hold GP4 high with a test command or a jumper to 3V3 through 1 kΩ. Read TAP and CARRIER\_IN.
3. Repeat with R2 = 150, 100 and 68 Ω.

- **Self-check:**
  - CARRIER\_IN keeps toggling with LM held on at every R2 (on chip, the clock must never stop during load modulation);
  - the TAP amplitude with LM on is recorded as a ratio against LM off. The full-wave simulation gave 128 / 474 = 27 %; half-wave LM with D3 should land around 30–60 %.
- **If not:** CARRIER\_IN stops with LM on: R2 is too low, or the field is too weak at that distance. Raise R2 one step, and note that the silicon has the same limit.

**M9: Pico tag over RF, then phones.** This is the 30 Nov gate. Needs M8.

1. Run T0 first: NTAG213 at the test spot.
2. Pico tag on, `lm=ext rw=12`, E2 at 1 cm. Run `rd reqa` 20 times, then T1–T6 through `rd`, then T11 (100 taps).
3. RxGain margin: step RFCfgReg down until tiny\_nfc replies fail. Repeat with the NTAG213 at the same spot.
4. Phones: Android (NXP TagInfo, then Chrome opens the URL) and an iPhone background read, 20 taps each (T12, T13). Keep the Pico sniffer logging (T14).

- **Self-check:**
  - ATQA 44 00, SAK 04 / 00, the correct UID;
  - T11 100 / 100;
  - tiny\_nfc fails no more than 1–2 RxGain steps before the NTAG213;
  - phones 20 / 20, the URL opens;
  - the T14 log shows each phone command the tag does not support, and NDEF still reads after it.
- **If not:**
  - If the RC522 reads but phones fail, compare the T14 logs with the M7 NTAG213 baseline. The first command where the two logs part ways is the finding. Unsupported commands (GET\_VERSION, READ\_SIG) need an RTL decision before 30 Nov.
  - A big RxGain gap means weak LM: revisit M8 (R2, D3, coil coupling).

### Phase C: the iCEBreaker running the tapeout RTL

**M10: FPGA build and board alive.** Needs: `emu/` written to the FPGA section's spec.

1. Run `make -C emu sha` and compare against the hashes of `src/nfc_top.v`, `nfc_core.v`, `nfc_rx.v` and `nfc_tx.v` at 1635ba4.
2. Run the `emu/sim` cocotb sessions: emulation, RF on both AFE models, hybrid.
3. `make e1`, then read the nextpnr report and program the board.
4. With nothing on the PMODs, send `?` over the UART.

- **Self-check:**
  - hashes identical (EMU-1);
  - all `emu/sim` sessions pass;
  - LUT use ≤ 80 % and `core_clk` timing met at 20 MHz (EMU-2);
  - LEDG blinks (heartbeat on `clk12`) and LEDR is on (no carrier);
  - `?` answers with uo = 0 and the field flag 0.
- **If not:** a hash mismatch stops everything, because the FPGA is not testing the tapeout RTL. A timing failure on `core_clk` usually means the clock never reached a global buffer, so check the nextpnr log for the promotion.

**M11: E1, the FPGA in emulation mode with the Pico P3 reader.** Needs M10 and M3.

1. Send `S 51 00`, then `R`.
2. Wire Pico GP11 → P1A3 (EXT\_CLK), GP12 → P1A4 (PAUSE\_IN) and P1B4 (LM\_SENSE) → GP13, with 100 Ω series resistors at the drivers and a common GND.
3. Run `python host.py p3`, then `soak -n 1000`.
4. Feed the same frame list to the Pico tag (M2) and to the FPGA, then diff the two logs.

- **Self-check:**
  - CLK\_MON 6.82 MHz;
  - STATE 0 after reset;
  - 11 / 11;
  - soak 0 errors, FDT histogram identical to M2;
  - reply bytes and FDT classes equal frame for frame between the Pico port and the RTL.
- **If not:**
  - Pico and FPGA disagree but the cocotb runs agree: suspect the wiring (EXT\_CLK ringing, a missing ground) before the RTL. Probe EXT\_CLK at the FPGA pin.
  - Off-by-one FDT only: pad and LUT delays on PAUSE\_IN.

**M12: E2, the FPGA in a real field.** Needs M11 and M9.

1. Send `S 50 00` (RF mode, analog-AFE model), then `R`, with the field on before the release.
2. Wire E2 CARRIER\_IN → P1A1 and P1A2 (LM\_OUT) → E2 J1.3. GP4 is disconnected; Pico GP2 stays on CARRIER\_IN as the sniffer.
3. Calibrate preset 6 (uio = 0x18, TM\_SEL = 6). With the RC522 at 1 cm, set the emu\_mpd count so that PAUSE\_MON (uo\[2\]) asserts 1.4–1.6 µs after the reader's pause start, as seen on TAP. Rebuild if the count changes.
4. Run T0, then T1–T6 and T11 via RC522.
5. Run T16: presets 1–7 (uio = 0x04 … 0x1C) × R1 1.1 k / 1.3 k / open, 1 000 frames each.
6. Run T18 hybrid (`S 50 01`, Pico GP3 → PAUSE\_IN) and T19 std-cell model (`S 50 02`).
7. Repeat the M9 phone set once on the FPGA.

- **Self-check:**
  - frame logs equal to M9's for the same reader sequence;
  - T16: 0 RX\_BAD at Q = 12 with preset 7 — the late-detect corner of the analog AFE;
  - hybrid and std-cell model pass T1–T6;
  - phones 20 / 20.
- **If not:** a T16 failure at presets 6–7 but not 4–5 means the pause ends before the late detector fires. That is the margin the silicon's analog AFE has at about 0.42 µs, so record which reader and Q caused it. A failure at every preset points at the comparator (M5 / M7), not the RTL.

### Phase D: silicon on the TT demo board

Every phase D milestone repeats a phase B or C milestone with the chip in the tag slot. Each result is therefore compared with a known-good reference run on the same bench.

**M13: power-on and digital identity, nothing external.** Needs: the chip, the demo board.

1. Before anything is wired, record the demo board's supply current with no project selected, then with tiny\_nfc selected.
2. From the demo board's own MicroPython, set ui = 0x51 (emulation mode) and uio = 0x00. Run its project clock at a low rate, such as 1 MHz, then pulse rst\_n.
3. Read uo\[7:0\] back through the demo board.

- **Self-check:**
  - the current step from selecting tiny\_nfc recorded (this is the baseline for later);
  - uo\[1\] (CLK\_MON) toggles at clk / 2;
  - STATE = 0 (IDLE);
  - uo\[0\] = 0;
  - ua\[1\] Hi-Z with TM\_SEL = 0: no DC level forced on a 100 kΩ pull to 0.9 V.
- **If not:** no CLK\_MON means the project is not selected, or the clock is not reaching the chip. Stop here and check against the demo board's documentation before wiring anything external.

**M14: S1, the chip in emulation mode with the Pico reader — the silicon smoke test.** Needs M13 and M11.

1. Set the RP2350's clk and ui\[1\] pins to inputs (Hi-Z). Check with the scope that nothing drives them.
2. Wire Pico GP11 → clk, GP12 → ui\[1\] and uo\[0\] → GP13, with 100 Ω series resistors and a common GND.
3. Run `python host.py p3`, then `soak -n 1000`.

- **Self-check:** 11 / 11; soak 0 errors; FDT histogram equal to M11 (FPGA) within ±1 cycle; write / read-back of pages 4–15 passes.
- **If not:**
  - A difference from M11 with identical wiring is a silicon finding. Capture CLK\_MON, STATE and LM on the LA, and compare with the gate-level simulation of the same frame.
  - Pass at low clock, fail at 13.6 MHz: a pad or timing issue. Sweep the Pico carrier down (`clk_sys` divider) to find the edge.

**M15: S2, hybrid — on-chip clock recovery, external pause.** Needs M14 and M12.

1. Move the E2 +1V8 jumper to the demo board's 1.8 V rail. Wire TAP → ua\[0\] (under 5 cm), E2 J1.3 ← uo\[0\], and Pico GP3 → ui\[1\]. Pico GP2 stays on CARRIER\_IN.
2. Turn the field on (RC522 at 1 cm). Set ui = 0x50 and uio = 0x01 (hybrid, analog AFE). Release rst\_n.
3. Run T0, then T1–T6 and T11. Then repeat with uio = 0x03 (std-cell AFE).

- **Self-check:**
  - CLK\_MON at 6.78 MHz whenever the field is on (the on-chip AFE is recovering the carrier);
  - T1–T6 pass and T11 100 / 100 with both AFEs;
  - the TAP amplitude with the chip attached is within 10 % of M7's at the same distance.
- **If not:**
  - No CLK\_MON in the field: the AFE does not see enough swing. Measure TAP at the pin and compare with the AFE's 15 mV sensitivity. Then try the other AFE.
  - TAP much lower than in M7: the pin or clamp is loading the tap. Check the +1V8 rail and the ua\[0\] lead length.

**M16: S3, full RF — on-chip pause detector, both AFEs, test mux.** Needs M15.

1. Set uio = 0x00 (RF mode, analog AFE). Disconnect GP3 from ui\[1\], but keep it on the LA as a reference.
2. Over 100 pauses, measure on the LA from the reader's pause start (TAP envelope on the scope, trigger) to uo\[2\] PAUSE\_MON rising. Compare with Pico GP3.
3. Run T0, T1–T6, T11–T15. Then repeat with uio = 0x02 (std-cell AFE).
4. T20: with the field on and LM off, step TM\_SEL 1–7 (uio = 0x04 … 0x1C) and read ua\[1\] buffered, then bypassed (uio\[5\] = 1, add 0x20).

- **Self-check:**
  - PAUSE\_MON asserts at least 0.34 µs before the pause ends: the Monte Carlo mean − 3 sd at ss / −40 °C; the post-layout range is 0.42–0.69 µs;
  - no PAUSE\_MON pulse outside reader pauses, including during the tag's own LM;
  - T1–T6, T11–T15 pass with both AFEs, phones 20 / 20;
  - the test-mux readings sit inside the post-layout corner spread in `analog/ana/corners_tmvt.csv`.
- **If not:**
  - Margin below 0.34 µs: compare this reader's fall time from M6. A slow reader eats the margin, and S2 (hybrid) is the fallback mode for it.
  - False pauses during LM: compare with the full-chip prediction (vt ≤ 0.31 V during LM), and read vt on the test mux (TM\_SEL = 1) during a reply.

## Tests and pass criteria

Run P1 and then P2 with phones first: before 30 Nov, only those two can still change silicon. A phone that needs a command the core lacks would mean an RTL change and a new revision. Everything else de-risks bring-up and can follow at leisure.

Each RF session starts with T0: an NTAG213 sticker read at the same reader position must pass first. The pass criteria are the simulated results of the submitted revision. A bench number outside them is a finding about the board or the model, to explain before moving on.

| Test | What | Stages | Pass |
| --- | --- | --- | --- |
| T1 | REQA → ATQA 44 00 | P1, E1, P2, E2, S1–S3 | FDT 1172 ± 1 cycles |
| T2 | ANTICOLLISION CL1 / CL2 (NVB 0x20) | all | CL1 88 00 54 54 + BCC, CL2 4E 46 43 3x + BCC, where x = UID\_CFG (full-chip run: 3A, BCC 71); BCC correct |
| T3 | SELECT CL1 → SAK 04, CL2 → SAK 00 | all | state ACTIVE on uo\[7:5\] = 3 |
| T4 | READ pages 0, 4, 15 + CRC; page 15 rollover | all | FDT 1236 ± 1; data equal to the default NDEF image |
| T5 | WRITE pages 4, 10, 15 + read-back | all | ACK, data read back (RW\_PAGES = 12) |
| T6 | WRITE UID / CC / page 16 / locked page | all | NAK, memory unchanged |
| T7 | lock0 / lock1 OTP semantics | P1, E1, S1 | bits only set, never clear |
| T8 | HLTA → REQA ignored → WUPA answered | all | as ISO 14443-3 |
| T9 | 1 000-iteration soak of T1–T8, random UID nibble | P1, E1, S1 | 0 errors, FDT histogram {0} or {±1} |
| T10 | pause length 28 / 34 / 41 cycles × MPD setting | P1, E1; with RF via RC522 ModWidthReg in P2, E2, S3 | 0 decode errors |
| T11 | RC522 on the Pico: `rd reqa`, anticollision CL1 / CL2, `rd read` pages 0–15 (PN532 + libnfc `nfc-mfultralight r` if available) | P2, E2, S2, S3 | UID + 16 pages, 100 / 100 taps |
| T12 | Android: NXP TagInfo identify + NDEF; Chrome opens https://tinytapeout.com | P2, E2, S3 | NfcA, ATQA 0x0044, SAK 0x00, Type 2; 20 / 20 taps on 2 phones |
| T13 | iPhone XS or later, background read | P2, E2, S3 | notification opens the URL, 20 / 20 |
| T14 | phone command log (Pico sniffer / `host.py monitor`) | P2, S3 | every command logged; NDEF still read after any GET\_VERSION / READ\_SIG / FAST\_READ probe |
| T15 | range, phone and PN532, external LM | P2, E2, S3 | ≥ 3 cm phone, ≥ 5 cm PN532 |
| T16 | antenna Q 10 / 12 / unloaded × pause presets (FPGA TM\_SEL 1–7, Pico `mpd`) | E2 (P2 partial) | 0 RX\_BAD in 1 000 frames at Q = 12 with preset 7 |
| T17 | tap amplitude and LM depth at 1.5 A/m (Pico bench reader) | P2, S3 | TAP 0.40–0.55 V pk LM off; modulation depth near the simulated 7.7 %; clock never stops during LM |
| T18 | hybrid mode, both AFEs | E2, S2 | T1–T6, T11 pass with uio = 0x01 and 0x03 |
| T19 | AFE\_SEL: analog vs std-cell in RF mode | E2, S3 | T1–T6, T11 pass with both |
| T20 | test mux: TM\_SEL 1–7, buffered and bypassed | S3 | readings within the post-layout corner spread |
| T21 | E2 board with no field | P2, E2 | no CARRIER\_IN chatter: PAUSE stays 1, no RX\_OK / RX\_BAD toggles over 60 s |

Record the results per test in `docs/EMULATION_RESULTS.md`, with LA captures for T1, T4 and T16.

## Risks and open items

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Q1 body diode (as drawn) | tank half-wave loaded with LM off; low LM contrast | fix 1: series Schottky D3; measure in T17 |
| High-capacitance TVS | tank detuned, tap swing wrong | fix 2: C\_j ≤ 5 pF part or diode strings; re-trim C2 |
| E2 comparator less sensitive than the chip AFE | pause starts earlier at the comparator than on chip | calibrate the FPGA preset 6 and the Pico `mpd` against PAUSE\_MON, as in the FPGA section |
| SB\_HFOSC tolerance | FPGA pause presets off by up to the oscillator tolerance | measure each preset once on the LA |
| Two drivers on clk / ui\[1\] on the demo board | contention, possible pad damage | set the RP2350 pins to Hi-Z before connecting; 100 Ω series resistors |
| RF pickup on jumper wires | false edges, RX\_BAD | short twisted jumpers, distance from L1, T21 |
| Pico `mpd` limited to 413 ns | Pico can't emulate the analog AFE's late detect | 8-bit `mpd` on PIO2 (firmware change); FPGA presets cover it meanwhile |

Open items:

- [ ] Apply fixes 1–3 to `e2_bench_afe.kicad_sch`, re-export the netlist, run ERC, and export the PDF (the open E2 item in the status doc).
- [ ] Firmware 1.1: defaults `rw=12` / `cc=rw`, `lm=off`, 8-bit `mpd`, GP13 reply sniffer; re-run `sim/run_all.sh`.
- [ ] Write `emu/` to the FPGA section's spec, run its cocotb sessions, then E1 with the Pico P3 reader.
- [ ] P1 on hardware, then P2 with phones, before 30 Nov (T12–T14 are the only tests that could still change silicon).
- [ ] Confirm on the TTSKY26e demo board: how to set the RP2350's clk / ui pins to Hi-Z, and where its 1.8 V chip rail and the ua\[0\] / ua\[1\] connectors are.
- [ ] Decide whether to drop the on-FPGA reader BFM from the 19 Nov plan, as this document proposes, and update `docs/EMULATION.md` to match.

## References

- [tiny\_nfc 2x2 revision](https://claude.ai/artifact/4khCEoaYS5qwh9iQAcwUoG): pins, AFE macro, Monte Carlo, full-chip co-simulation.
- [Design, protocol and verification reference](https://claude.ai/artifact/KHMkiGCnS3cHiEXYCfu2zx): ISO 14443-A timing, commands, clocking, RTL (1x2 build).
- Repository files read for this document (D:\\MY\\asic\\tapeouts\\TTsky26e\\tiny\_nfc @ 1635ba4 and D:\\MY\\asic\\tiny\_nfc\_2026): `docs/EMULATION.md`, `pico/README.md`, `pico/main.c`, `src/nfc_top.v`, `info.yaml`, `analog/fullchip/sysnet.py`, `hw/e2_bench/e2_bench_afe.kicad_sch` + `_bisect/e2.net`.
- [Tiny Tapeout analog specs](https://tinytapeout.com/specs/analog/): analog path under 500 Ω / 5 pF, 4 mA.
- [iCEBreaker pin constraint file](https://bio.cba.mit.edu/pub/ring/-/blame/master/GPIO/iCE40/icebreaker.pcf).
