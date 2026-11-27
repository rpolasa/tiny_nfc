# tiny_nfc — Emulation Checkpoint Plan (Pico 2 W, then iCEBreaker / iCE40UP5K)

> **2x2 build (27 Nov 2026):** the chip now has 48 bytes of writable memory (pages 4-15, i.e. `cfg rw=12`), no on-chip load-modulation switch (ua[1] is the analog test-mux output; LM only via uo[0] and an external MOSFET, so the `lm=onchip` / 575 ohm on-chip-equivalent experiments no longer apply to silicon), and a transistor-level AFE (selected by default, uio[1]=0) besides the std-cell one. Hybrid mode (uio[0]=1) takes the pause from ui[1] while the core runs on the AFE clock.


**Checkpoint goal:** before the TTSKY26e submission (30 Nov 2026), prove on real hardware that the
*exact* RTL that goes to silicon (`src/nfc_core.v`, `nfc_rx.v`, `nfc_tx.v`) is read by real
readers and phones, and freeze the open decisions that only hardware can settle.

The checkpoint is passed when **EG-1 … EG-6** (exit gates, §6) are all green.

## 0. Stage P — Raspberry Pi Pico 2 W (before the FPGA)

The Pico 2 W (RP2350, 150 MHz, 3 PIO blocks = 12 state machines, 520 kB SRAM, 3.3 V I/O, pre-soldered
headers for a breadboard) cannot run the Verilog, but its PIO can follow the 13.56 MHz carrier **edge by
edge**, so a C port of the tag core answers with cycle-exact timing. That settles the hardware questions
(antenna, Q, load-modulation strength, what phones send, read-only behaviour) days before the FPGA, and the
same reader code later drives the silicon in emulation mode.

| Sub-stage | Pico role | Setup | Proves |
|---|---|---|---|
| P1 loopback | reader **and** tag on one Pico: reader SMs make a gated carrier + Miller pauses on GP10, tag SMs receive it on GP2; tag LM on GP4 looped to the reader's sense input GP13 (jumpers GP10→GP2, GP4→GP13) | 2 jumper wires, USB | firmware reader and firmware tag against each other and against `model/iso14443a.py` vectors; same 11 checks as cocotb |
| P2 RF tag | tag only, on the E2 analog board (U2 → GP2, GP4 → Q1, GP5 → Q2) | antenna board, PN532, phones | EG-2 … EG-6 (reader / phone interoperability, Q and detector window, LM path range, read-only CC) |
| P3 silicon reader | reader only: free-running clock GP11 → TT `clk`, pause level GP12 → `ui[1]`, `ui[0]` = 1, `uo[0]` → GP13 | TT demo board after tapeout | the chip in emulation mode (ui[0]=1); the same firmware as P1 |

PIO state machines, all at `clk_sys` = 150 MHz, clkdiv 1 (firmware in `pico/`, built and simulated; see
`pico/README.md`):

| SM | Function | How |
|---|---|---|
| `nfc_tag_rx` (PIO0) | missing-pulse detector + interval counter (= on-chip MPD + `nfc_rx` counter) | polls the carrier pin every 2 clk (13.3 ns); no edge for `mpd` polls (default 16 ≈ 230 ns, 1–31 settable) raises PAUSE (GP3) — the first rising edge ends the pause and pushes the number of carrier edges since the previous pause end; on edge N+1 after a pause end it raises PIO IRQ 1 (the FDT point) |
| `nfc_tag_tx` (PIO0) | load modulation (= `nfc_tx`) | on IRQ 1, if firmware has queued a reply, shifts one slot per 8 carrier rising edges (fc/16 subcarrier) to the LM pin, so modulation is **carrier-synchronous** like the silicon; nothing queued = no answer |
| `nfc_reader` (PIO1) | reader for P1/P3 | one carrier period = 11 clk (13.64 MHz, 6 high/5 low); per period one TX bit (carrier on/pause) from an endless 16 KB DMA ring and one LM sample into a second ring, so TX word k and RX word k cover the same 32 periods; GP10 gated carrier, GP11 free-running clock, GP12 pause level, GP13 LM sense |

The two tag programs use 30 of the 32 PIO0 instruction slots. N = 1170 gives FDT = 1172/fc exactly (1236/fc
via 8 leading silent slots when the last bit is '1'), checked cycle by cycle in `pico/sim/test_p1_sim.py`.

Firmware (C, pico-sdk 2.1.1, Cortex-M33, image runs from SRAM): core 1 is the tag — Miller decode from the
intervals with the **same thresholds as the RTL** (40 / 130 / 194, EOF after 25 µs ≈ 340/fc without a pause),
deframer + CRC_A, the ISO 14443-3A state machine and Type 2 memory (`pico/nfc_tag_core.c`, a line-by-line port
of `nfc_rx.v`/`nfc_core.v`/`nfc_tx.v`; `RW_PAGES` 0–12 and CC byte 3 RW/RO are run-time settings), reply
builder, and a frame log (EMU-10). The reply is queued about 30 µs after the last pause end against the 86 µs
FDT; a reply that would be later than 78 µs is dropped and counted (`late`). Core 0 runs USB-CDC and the reader.
The C port was checked against the RTL on 1200 random frames (`test/test_cport.py`).

Reader side (P1/P3): carrier 13.64 MHz (`clk_sys` 150 MHz / 11; exact 13.56 MHz is not needed when everything
is counted in carrier cycles); pauses gate the carrier for 28–41 cycles (`cfg pl=`); the response is decoded by
sampling the LM line once per carrier cycle.

What stage P does **not** prove: that the *Verilog* behaves the same in a real field (EMU-1), because the
Pico runs a port. That is what the FPGA stage (E1/E2) is for; cocotb RTL and gate-level runs already cover
it in simulation, so E1/E2 shrink to a confirmation run.

## 1. Strategy

Three emulation levels, each re-using the previous one. Level E1 needs only the iCEBreaker; E2 adds a
small analog front-end board built from discrete parts that is **also the silicon bring-up board**
(same pinout as the TT demo board), so nothing is thrown away after tapeout.

| Level | What runs on the FPGA | Stimulus / observer | Proves |
|---|---|---|---|
| E1 digital loopback | tag core (unchanged RTL) + on-FPGA ISO 14443A reader BFM | Python host over UART, re-using `model/iso14443a.py` and the cocotb test list | protocol, timing in carrier cycles, FDT, every command path — same as TT emulation mode (ui[0]=1) |
| E2 RF with discrete AFE | tag core clocked by the **recovered carrier**, digital missing-pulse detector (emulates the on-chip MPD) | PN532-class reader, Android phone, iPhone XS+ | real-field operation: clock recovery, pause detection with a real antenna Q, load modulation, phone compatibility |
| E3 pin-identical | as E2, FPGA pins mapped to the TT pinout (ui/uo/ua equivalents) | same as E2 | the antenna board plugs onto the TT demo board unchanged after silicon returns |

What emulation **cannot** prove: the on-chip AFE itself (std-cell Schmitt, poly-R/MIM timer, einvp
switch). That is covered by ngspice PVT corners (`analog/spice/corners.csv`) and by the silicon AFE
characterisation in the bring-up plan. E2 *does* emulate the AFE's behaviour (thresholds, detector
delay, series resistance of the TT analog path), so the system-level margins are checked.

## 2. Requirements (EMU-x)

| ID | Requirement | Pass criterion | Level |
|---|---|---|---|
| EMU-1 | Identical RTL | `nfc_core.v`, `nfc_rx.v`, `nfc_tx.v` byte-identical to the tapeout files (checked by `sha256sum` in the build log) | all |
| EMU-2 | Fits iCE40UP5K | ≤ 80 % LUTs, timing met at 13.56 MHz core clock (nextpnr report) | E1 |
| EMU-3 | Protocol regression on hardware | the 11 cocotb checks (§5 T1–T11) pass 1 000 consecutive iterations, 0 errors | E1 |
| EMU-4 | Frame delay time | measured REQA→ATQA FDT = 1172/fc, READ→data = 1236/fc, ±1 cycle (logic analyser, carrier-cycle count) | E1, E2 |
| EMU-5 | Reader interoperability | PN532 (libnfc `nfc-list`, `nfc-mfultralight r`) reads UID and all 16 pages, 100 / 100 taps | E2 |
| EMU-6 | Phone — Android | NXP TagInfo / NFC Tools: NfcA, ATQA 0x0044, SAK 0x00, Type 2, NDEF URI; Chrome opens the URL with no app; 20 / 20 taps on 2 phones | E2 |
| EMU-7 | Phone — iPhone | iPhone XS or later, background read: notification opens https://tinytapeout.com, 20 / 20 taps | E2 |
| EMU-8 | Range | ≥ 3 cm phone, ≥ 5 cm PN532 with external MOSFET LM; record on-chip-equivalent LM (MOSFET + 575 Ω series) range | E2 |
| EMU-9 | Pause detection margin | with antenna Q set to 10 and 12, 0 RX_BAD in 1 000 frames; detector delay sweep 150 / 230 / 300 ns (ngspice corner range) all pass | E2 |
| EMU-10 | Unsupported commands | log every command a phone sends (FPGA command logger); phones still read NDEF after GET_VERSION / READ_SIG / FAST_READ probes | E2 |
| EMU-11 | Read-only behaviour (Option A) | with CC byte 3 = 0x0F and lock bits set, phones report "read-only", read still works, no write attempt | E2 |
| EMU-12 | Pin-identical | E3 board connects to FPGA through the TT-pinout adapter; same results as E2 | E3 |

## 3. Architecture of the emulation build

```
                         iCEBreaker (iCE40UP5K, 12 MHz osc)
 +------------------------------------------------------------------------------+
 |  PLL 12 -> 96 MHz (detector clock)        PLL 12 -> 13.5 MHz (E1 carrier)    |
 |                                                                              |
 |  E1:  reader_bfm  --pause-->  [ nfc_core  (unchanged RTL) ]  --lm-->  manch. |
 |        ^  Miller encoder, FDT timer, Manchester decoder, CRC check   decoder |
 |        |                                                                     |
 |  uart_bridge (115200)  <--> host: python emu/host.py (iso14443a.py)          |
 |                                                                              |
 |  E2:  CARRIER_IN (Pmod, Schmitt out) --> GB --> core_clk                     |
 |       dig_mpd: 96 MHz counter, no carrier edge for N cycles -> pause         |
 |       lm -> LM_OUT (Pmod) -> MOSFET on the antenna board                     |
 |       cmd_logger: every decoded frame -> UART (what phones really send)      |
 |       LEDs: field present / ACTIVE / RX_OK / RX_BAD                          |
 +------------------------------------------------------------------------------+
```

* **reader_bfm (E1):** Verilog ISO 14443A PCD — encodes host bytes into modified-Miller pauses
  (configurable pause length 28–41 cycles), measures the tag FDT in carrier cycles, decodes the
  Manchester/subcarrier response, checks parity/CRC and returns bytes + FDT + flags to the host.
* **dig_mpd (E2):** emulates the on-chip missing-pulse detector: carrier edges are synchronised into
  the 96 MHz domain; PAUSE asserts when no edge is seen for `N × 10.4 ns` (N programmable over UART:
  150–300 ns covers the ngspice corner range of 185–287 ns) and releases on the first edge.
* **Carrier clock:** in E2 the core runs on the recovered carrier (global buffer), exactly as on
  silicon — the clock stops during pauses. In E1 a 13.5 MHz PLL clock is used (all timing is in cycles,
  so 13.5 vs 13.56 MHz does not matter).
* **Mode muxes, reset synchroniser and debug outputs** are taken from `src/nfc_top.v` unchanged; the
  analog macro `nfc_afe` is replaced by `emu_afe.v` (E2) or tied off (E1).

Resource estimate: tag core ≈ 1 900 ASIC cells → ≈ 1 600–2 200 LUT4; reader BFM ≈ 800; UART + logger
≈ 400 → ≈ 3 000–3 400 of 5 280 LUTs (≈ 60 %).

## 4. Analog front-end board (E2/E3) — discrete equivalent of the on-chip AFE

Built on perfboard (no PCB lead time), Pmod-compatible, later reused on the TT demo board.
Schematic: see the "E2 emulation bench" drawing in the design document.

| Block | Parts (suggested) | Emulates |
|---|---|---|
| Antenna | 40 × 40 mm, 4 turns 0.5 mm enamelled wire on a card former (≈ 1.3 µH) | design antenna |
| Tuning | C0G 82 pF + 5–30 pF trimmer, tune to 13.56 MHz with a VNA / NanoVNA | |
| Q setting | damping resistor footprint: 1.1 kΩ (Q ≈ 10) / 1.3 kΩ (Q ≈ 12) / open | antenna Q sweep (EMU-9) |
| Tank clamp | 2 × BAT54S back-to-back strings or a bidirectional TVS ≈ 6 V | tank clamp |
| Sense tap | 10 pF / 100 pF capacitive divider, 2 × 100 kΩ bias to 0.9 V, BAT54S to 0 / 1.8 V | ua[0] network |
| Clock squarer | 1 nF AC coupling → 74LVC1GU04 (unbuffered inverter) self-biased by 1 MΩ → 74LVC1G14 (Schmitt). A self-biased Schmitt alone would oscillate | on-chip inv_1 (self-biased) + Schmitt latch |
| Load modulation | logic-level N-MOSFET + 150 Ω across the tank (external path); second MOSFET + **575 Ω series** to the tap node (on-chip-path equivalent: TT pad path + einvp) | uo[0] and ua[1] paths |
| Supply | 3.3 V from the Pmod, 1.8 V LDO for the tap bias | |

The same board, with the FPGA Pmod replaced by the TT demo-board Pmod adapter, becomes the bring-up
board for the silicon (E3).

## 5. Test list

| Test | Description | E1 | E2 | E3 |
|---|---|---|---|---|
| T1 | REQA → ATQA 44 00, FDT 1172 | ✔ | ✔ (PN532) | ✔ |
| T2 | ANTICOLLISION CL1 / CL2 (NVB 0x20) | ✔ | ✔ | ✔ |
| T3 | SELECT CL1 → SAK 04, CL2 → SAK 00, ACTIVE | ✔ | ✔ | ✔ |
| T4 | READ pages 0, 4, 14 + CRC, FDT 1236 | ✔ | ✔ | ✔ |
| T5 | WRITE page 5 + read-back; ACK | ✔ | ✔ (raw) | ✔ |
| T6 | WRITE UID page / locked page / ROM page → NAK | ✔ | ✔ (raw) | ✔ |
| T7 | Bad CRC ignored | ✔ | – | – |
| T8 | HLTA → REQA ignored → WUPA answered | ✔ | ✔ | ✔ |
| T9 | Bit-split anticollision NVB 0x35 | ✔ | (libnfc raw) | – |
| T10 | Pause length sweep 28–41 cycles × detector delay 2–8 cycles | ✔ | – | – |
| T11 | 1 000-iteration soak of T1–T8, random UID nibble | ✔ | – | – |
| T12 | Android: TagInfo identify + NDEF; Chrome opens URL | – | ✔ | ✔ |
| T13 | iPhone XS+: background read notification | – | ✔ | ✔ |
| T14 | Phone command log (what each phone actually sends) | – | ✔ | – |
| T15 | Range: phone / PN532, external LM vs 575 Ω on-chip-equivalent LM | – | ✔ | ✔ |
| T16 | Antenna Q 10 / 12 / unloaded × detector delay 150 / 230 / 300 ns | – | ✔ | – |
| T17 | Option A build (CC = 0F): phones report read-only, still read | – | ✔ | – |

## 6. Exit gates (checkpoint decision)

| Gate | Condition | Decision it feeds |
|---|---|---|
| EG-1 | E1: T1–T11 pass, 1 000-iteration soak clean | RTL frozen for tapeout |
| EG-2 | E2: PN532 reads 100/100 | AFE thresholds and FDT trim default (ui[3:2] = 00) confirmed |
| EG-3 | E2: Android + iPhone read the URL | phone compatibility — if a phone needs GET_VERSION / READ_SIG, add it to the RTL **before** submission |
| EG-4 | E2: T16 clean at Q = 12 with 300 ns detector | antenna Q limit and MPD window confirmed |
| EG-5 | E2: T15 on-chip-equivalent LM range recorded | keep or drop the ua[1] on-chip switch / analog pin count |
| EG-6 | E2: T17 | Option A (read-only CC) vs Option B (2x2, 48 B RW) |

If EG-3 fails because of an unsupported command, the fix is an RTL change in `nfc_core.v`, re-run
RTL + GL regressions and re-harden (≈ 1.5 h in the container), then repeat E1/E2.

## 7. Schedule to the 30 Nov deadline

| Day (Nov 2026) | Work | Gate |
|---|---|---|
| 19–20 | Stage P1: PIO programs + C port + loopback test on the Pico 2 W; E1 FPGA build starts in parallel | P1 = 11 checks pass |
| 20–22 | Build the analog board (perfboard), tune the antenna with a NanoVNA; stage P2 with PN532 | EG-2 |
| 22–23 | P2 with phones, Q / detector sweep, range, read-only build; command log | EG-3 … EG-6 |
| 23–24 | FPGA E1 (identical RTL, 1 000-iteration soak) and a short E2 confirmation on the same board | EG-1 |
| 24–26 | Apply decisions (CC byte, commands, pins), re-run RTL/GL, re-harden, precheck | — |
| 26–28 | Final GDS, push to the TT analog template repo, GitHub gds + precheck green, submit | submission |
| 29–30 | Buffer | |

## 8. Tools

* Pico 2 W: pico-sdk 2.x + arm-none-eabi-gcc (CMake), `.uf2` drag-and-drop (BOOTSEL); USB-CDC log at 115 200.

* FPGA: yosys + nextpnr-ice40 + icepack (pip `yowasp-yosys yowasp-nextpnr-ice40`, runs in the
  IIC-OSIC-TOOLS container or on Windows); programming: `iceprog` / `openFPGALoader -b icebreaker`
  from the OSS CAD Suite on Windows.
* Host: Python 3 + pyserial, re-using `model/iso14443a.py`; libnfc for the PN532.
* Instruments: logic analyser ≥ 25 MS/s (pause, RX_OK, LM, core clock / 2), NanoVNA for antenna tuning,
  oscilloscope for the tap waveform.

## 9. Deliverables

| Path | Content |
|---|---|
| `pico/` | stage P firmware: `nfc_tag.pio`, `nfc_reader.pio`, `nfc_tag_core.c` (C port of the core), `nfc_reader_codec.c`, `main.c`, CMake; prebuilt `tiny_nfc_pico.uf2`; `sim/` host-side verification (PIO simulator, C-port tests) |
| `pico/host.py`, `pico/session.py`, `pico/run_p1.bat` | P1/P3 regression over USB-CDC (same 11 checks as cocotb), soak, sweep, P2 frame monitor (CSV log) |
| `emu/rtl/emu_top.v` | iCEBreaker top: PLLs, mode select, reader BFM, UART bridge, dig_mpd, cmd logger |
| `emu/rtl/reader_bfm.v`, `emu/rtl/dig_mpd.v`, `emu/rtl/uart.v` | emulation-only blocks |
| `emu/icebreaker.pcf`, `emu/Makefile` | pin constraints and build (`make e1`, `make e2`, `make prog`) |
| `emu/host.py` | E1 regression + soak, E2 command-log viewer |
| `emu/sim/` | cocotb test of the emulation top (BFM ↔ core) before it goes on the board |
| `docs/EMULATION_RESULTS.md` | results per test, gate status, photos / LA captures |
