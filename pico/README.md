# tiny_nfc — stage P: Raspberry Pi Pico 2 W emulation

> **Firmware 1.1a (29 Nov 2026, M6 finding):** RC522 SPI timing. 1.1 toggled NSS within ~7 ns between
> transfers, so the MFRC522 merged back-to-back accesses (init readback wrong, every REQA `coll errreg=8C`).
> 1.1a: >= 200 ns NSS set-up/hold, >= 1 us NSS high; `rd init [kHz]`; `rd spitest [n]` (M6 self-check:
> errors=0). Bench: spitest 1000/0 at 3.95 MHz, clone RC522 VersionReg 82, NTAG213-compatible stickers read
> (UID maker 53, 45 pages). Tag code unchanged: P1 11/11 at rw=12, READ det+proc 47 us.

> **Firmware 1.1 (29 Nov 2026, M3 passed on the bench):** defaults `rw=12 cc=rw` (the 2x2 chip);
> reply streamed (decode + set-up + first FIFO words, rest generated while sending: READ det+proc 47 us,
> was 67 us on 1.0b, guard 78 us); `cfg lm=off` (decode/log only, `quiet=` in `tag`); `tm reset` fixed;
> RC522 `rd ...` commands on SPI0 (SDA GP17, SCK GP18, MOSI GP19, MISO GP16, RST GP20; see
> fw_test/1.1/README.md); P1 checks follow the board's `rw` (c08: page 16 at rw=12). Bench: P1 11/11 at
> rw=12 and rw=2, soak 200/200 {0: 1800}, sweep clean, lm=off silent. `late`/`abort`/`quiet` count since
> power-up (not cleared by `reset`).

> **Firmware 1.0b (28 Nov 2026, bench finding M2):** on hardware, 1.0 dropped every READ reply as
> `late` (c06/c07 fail): core 1 needed more than the 53 us left after the 25 us EOF wait to expand an
> 18-byte reply into slots bit by bit (1.0a-tm measured ATQA alone at 13 us). 1.0b builds the slot words
> with a 64-bit accumulator (ATQA 8 us) and passes P1 11/11, soak 200/200 ({0: 1800}) and the sweep on
> the bench. `sim/test_slots.c` proves the new builder bit-exact against the 1.0 code. New command
> `tm` / `tm reset`: EOF timing per reply kind (det = last pause end -> processing, proc = tag_rx_eof),
> printed in full by `python host.py cmd tm`.

> **2x2 build (27 Nov 2026):** the chip now has 48 bytes of writable memory (pages 4-15, i.e. `cfg rw=12`), no on-chip load-modulation switch (ua[1] is the analog test-mux output; LM only via uo[0] and an external MOSFET, so the `lm=onchip` / 575 ohm on-chip-equivalent experiments no longer apply to silicon), and a transistor-level AFE (selected by default, uio[1]=0) besides the std-cell one. Hybrid mode (uio[0]=1) takes the pause from ui[1] while the core runs on the AFE clock.


The Pico 2 W runs the tiny_nfc tag (a line-by-line C port of `src/nfc_rx.v`, `nfc_core.v`, `nfc_tx.v`)
on a PIO front end that follows the 13.56 MHz carrier edge by edge, so the tag answers with
cycle-exact FDT exactly like the silicon. A PIO reader on the same board checks it (P1) and later drives
the real chip in emulation mode (P3).

## 1. What you need

| Item | P1 loopback | P2 RF tag | P3 silicon |
|---|---|---|---|
| Raspberry Pi Pico 2 W (with header) + USB cable | ✓ | ✓ | ✓ |
| 2 jumper wires (female–female or on a breadboard) | ✓ | | |
| Analog board (antenna, comparator, Q1/Q2), PN532 or ACR122U, phones | | ✓ | |
| TT demo board with the tiny_nfc chip | | | ✓ |
| PC: Python 3.8+ with `pip install pyserial` | ✓ | ✓ | ✓ |

## 2. Flash

1. Hold **BOOTSEL**, plug the USB cable, release: a drive `RP2350` appears.
2. Copy `tiny_nfc_pico.uf2` onto it. The board reboots and shows up as a USB serial port
   (Windows: `COMx`, *USB Serial Device*).
3. `python host.py ports` lists it; `python host.py cmd ping` → `pong tiny_nfc_pico 1.0`.

There is no LED indication (the Pico 2 W LED hangs off the wireless chip, whose driver would need a PIO
block that the NFC programs use).

## 3. Pins

| GPIO | Dir | Function | P1 | P2 | P3 |
|---|---|---|---|---|---|
| GP2 | in | tag carrier input (square wave) | ← GP10 | ← comparator U2 | – |
| GP3 | out | tag PAUSE from the missing-pulse detector (= chip `uo[2]`) | scope | scope | – |
| GP4 | out | tag LM, external switch Q1 (`cfg lm=ext`, default) | → GP13 | → Q1 gate | – |
| GP5 | out | tag LM, on-chip-like switch Q2 (`cfg lm=onchip`) | (→ GP13) | → Q2 gate | – |
| GP6 / GP7 | out | RX_OK / RX_BAD toggle per frame (= `uo[3]` / `uo[4]`) | scope | scope | – |
| GP10 | out | reader gated carrier 13.64 MHz | → GP2 | – | – |
| GP11 | out | reader free-running clock 13.64 MHz | – | – | → TT `clk` |
| GP12 | out | reader pause level (1 = pause) | – | – | → TT `ui[1]` |
| GP13 | in | reader LM sense | ← GP4 | – | ← TT `uo[0]` |
| GND | | common ground | | ✓ | ✓ |

All levels 3.3 V. Inputs have no pull resistors (RP2350 erratum E9) — never leave GP2 / GP13 floating
while a test runs. In P3 tie TT `ui[0]` (MODE) high, `ui[3:2]` = 0, `ui[7:4]` = 5 (UID strap of the tests).

## 4. Stage P1 — loopback (proves the firmware against the cocotb checks)

Wire **GP10 → GP2** and **GP4 → GP13**, then

```
run_p1.bat                (Windows; or: python host.py p1)
```

Expected: `P1 loopback: 11/11 checks pass`, FDT 1172 for frames ending in '0' and 1236 for frames ending
in '1', `late=0`. Then:

```
python host.py soak -n 200      # 200 sessions, FDT error histogram should be {0: ...} (or +-1)
python host.py sweep            # MPD timeout 4..31 polls x pause 28/34/41 cycles
python host.py cmd "cfg lm=onchip"   # then move the GP13 jumper to GP5 and rerun p1
```

Results land in `results/pico_*.json`.

## 5. Stage P2 — RF tag with a phone / PN532

Comparator output → GP2, GP4 → Q1 gate (and/or GP5 → Q2 gate), common ground. Stop the on-board reader
and watch every frame:

```
python host.py monitor --reader-off
```

Each line shows time, OK/BAD, the decoded command (REQA, ANTICOLL CL1, SELECT CL2, READ page n,
GET_VERSION …), the raw bytes, the reply and the ISO state. A CSV goes to `results/`. Frames with no
answer are summarised at the end — this is how we learn which commands a phone sends before giving up
(exit gates EG-3/EG-4). Useful settings while tuning the board:

```
python host.py cmd "cfg mpd=24"          # longer missing-pulse window (slow reader ring-down)
python host.py cmd "cfg cc=ro rw=0"      # Option A image: read-only CC (0x0F)
python host.py cmd "cfg rw=12"           # Option B image: 12 writable pages
python host.py cmd "cfg fdt=-2"          # trim the FDT point by carrier cycles
python host.py cmd tag                   # state + counters: sof eof ok bad ferr reply late abort
python host.py cmd mem                   # 64-byte memory image
```

## 6. Stage P3 — the chip in emulation mode

GP11 → `clk`, GP12 → `ui[1]`, `uo[0]` → GP13, `ui[0]` = 1, common ground. Then
`python host.py p3`: the same 11 checks run against the silicon (the state checks are skipped because
the ISO state is on `uo[7:5]`, not read back).

## 7. USB command reference

| Command | Answer |
|---|---|
| `ping` | `pong tiny_nfc_pico 1.0` |
| `cfg [mpd=1..31] [fdt=±n] [lm=ext\|onchip] [uid=0..15] [rw=0..12] [cc=rw\|ro] [pl=8..60] [reader=on\|off]` | current configuration |
| `reset` | power-on reset of the tag (memory back to the default NDEF image) |
| `t <bits>` | one reader frame (data bits incl. parity, '0'/'1'): `r <fdt> <n> <bits>` or `r none` |
| `tag` | `tag state=… sof eof ok bad ferr reply late abort` |
| `mem` | 64 bytes hex |
| `log` | frames since the last call: `l <t_us> <nbytes> <nbits> <ok> <bad> <state> <reply> <slots> <late> <hex>` … `l end` |

## 8. How it works

```
   reader (PIO1, 11 clk / carrier period)            tag (PIO0)                     core1 (C port)
 TX ring --DMA--> [nfc_reader] --GP10-----GP2--> [nfc_tag_rx] --count FIFO--> tag_rx_interval()
 RX ring <--DMA-- [nfc_reader] <-GP13-----GP4--- [nfc_tag_tx] <--slot FIFO--- tag_rx_eof() -> slots
                                                      ^ IRQ 1 at N+1 carrier edges after the pause end
```

* `nfc_tag_rx` — missing-pulse detector (no edge for `mpd` × 13.3 ns) and carrier-edge counter.
  Pushes the number of edges between pause ends (= `cnt` of `nfc_rx`) and raises IRQ 1 on edge
  N+1 = 1171 after a pause end (FDT point).
* core 1 — Miller decoder with the RTL thresholds (40 / 130 / 194), end of frame after 25 µs without a
  pause, deframer, CRC, ISO 14443-3A state machine, Type 2 memory; builds the reply as slots (one slot =
  8 carrier cycles of load modulation on/off, so fc/16 subcarrier) and queues it in the TX FIFO well
  before the FDT point (dropped and counted as `late` if it would be after 78 µs).
* `nfc_tag_tx` — at IRQ 1 sends the queued slots, one per 8 carrier rising edges, so the modulation is
  locked to the reader's carrier like the silicon.
* `nfc_reader` — per carrier period takes one bit (carrier on / pause) from an endless DMA ring and
  samples LM once into a second ring; a frame is sent by clearing its pause bits in the TX ring.

## 9. Verification done before hardware (`sim/`, no Pico needed)

| Test | What | Result |
|---|---|---|
| `test/test_cport.py` (cocotb) | C port vs RTL `nfc_core`: 1200 random state-aware frames (REQA/WUPA, anticollision with random NVB splits, SELECT right/wrong UID and CRC, READ/WRITE incl. locks and ROM pages, HLTA, unsupported commands, garbage) — replies bit-exact, FDT class and ISO state equal | pass |
| `sim/test_codec.py` | the 11 checks at frame level, pause 28/34/41, interval jitter up to ±12 cycles; Option A/B memory images; 3000 random frames then WUPA | pass |
| `sim/test_p1_sim.py --sweep` | the assembled PIO machine code of all three SMs simulated at 150 MHz with 2-flop input synchronisers, jumpers, FIFOs, IRQs and the CPU loops; 11 checks at default, pause 28/41, MPD 6/31, CPU latency 45 µs, LM on GP5; FDT measured 1172/1236 exactly; negative checks (late CPU, too-short MPD) | pass |
| `sim/test_host.py` | `host.py p1` and `soak` against a fake serial Pico | pass |

Run everything with `bash sim/run_all.sh` (Linux / the IIC-OSIC-TOOLS container; the PIO simulator needs
`pioasm` — set `PIOASM=/path/to/pioasm`).

Not covered by simulation (first things to look at on the bench): GPIO pad delays and slew (could shift
the measured FDT by ±1 cycle — use `--tol` and `cfg fdt=`), the comparator duty cycle in P2, USB timing.
If P1 shows FDT off by exactly ±32 cycles, the reader's TX/RX ring alignment assumption is wrong — report it.

## 10. Rebuilding the firmware

```
git clone -b 2.1.1 https://github.com/raspberrypi/pico-sdk && (cd pico-sdk && git submodule update --init lib/tinyusb)
sudo apt install cmake gcc-arm-none-eabi libnewlib-arm-none-eabi      # or the VS Code Raspberry Pi Pico extension on Windows
mkdir build && cd build && cmake .. -DPICO_SDK_PATH=../pico-sdk && make -j
```

Output: `build/tiny_nfc_pico.uf2` (prebuilt copy in this folder: SDK 2.1.1, arm-none-eabi-gcc 13.2).
