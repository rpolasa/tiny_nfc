## How it works

tiny_nfc is a semi-passive ISO/IEC 14443A tag with an NFC Forum Type 2 memory, built in SKY130 on a 2x2 analog tile
(v7). The digital logic sits at x < 124 um under its pins; the analog region (x >= 124 um) holds two hard macros,
both fed from ua[0]:

* **AFE macro (nfc_afe_ana, macro v4, unchanged from v6)** - clamped antenna voltage AC-coupled (0.9 pF MIM) into
  two resistively loaded differential preamps (constant-gm bias), a hysteresis comparator, a 5T OTA and a 6T
  Schmitt trigger: the output is the 13.56 MHz carrier clock (about 2-7 mV pk sensitivity over PVT). Its
  **missing-pulse detector** (edge differentiators + RC timer + Schmitt) raises PAUSE when the clock stops.
  It also carries the analog test-mux buffer that drives ua[1].
* **Envelope pause detector (nfc_envpd, new in v7)** - own bias and AC coupling. An NMOS peak follower gives the
  carrier envelope; a matched replica gives its zero-amplitude level vz. The comparator (lvt PMOS input + gain
  stage + Schmitt) declares a pause when the envelope falls below a threshold and releases it above a higher one:
  * adaptive: 0.4 / 0.6 of the averaged envelope (amplitude-independent; works from about 0.3 V pk at the pin),
  * external: the same taps of a reference voltage applied to ua[1],
  * fixed: 30/45 mV or 60/90 mV above vz (nominal at 27 C; derived from the bias current, -25 % / +80 % over PVT).
* **Protocol core** - REQA/WUPA, 7-byte UID cascade with bit-oriented anticollision, SELECT, HLTA, Type 2
  READ/WRITE with ACK/NAK; modified-Miller decoding from cycle counts between pause ends; Manchester on an
  fc/16 subcarrier; responses 1172 / 1236 cycles after the last pause (2 cycles of envelope release lag taken off
  automatically for PSEL 1-4, plus FDT_TRIM). The core clock is either the recovered carrier (stops in pauses, like a
  passive tag) or the clk pin (continuous 13.56 MHz). The receiver is blanked while the tag answers (its own load
  modulation would look like pauses), and with the continuous clock pauses shorter than 2 cycles are ignored.
* **Memory** - 16 pages x 4 bytes: UID, lock bytes (OTP), CC (E1 10 06 00) and an NDEF URI record
  "https://tinytapeout.com". Page 4 is writable (RW_PAGES = 1, sized to the digital area); pages 5-15 are ROM.
* **Load modulation** - uo[0] drives the gate of an external logic-level MOSFET across the antenna tank.

## Pin settings

| Pins | Function |
|---|---|
| ui[0] CLK_SRC | 0 = recovered carrier, 1 = clk pin (continuous 13.56 MHz) |
| uio[0] PAUSE_SRC | 0 = AFE pause (PSEL), 1 = ui[1] |
| {ui[4], uio[6], uio[1]} PSEL | 0 missing-pulse (default), 1 envelope adaptive, 2 envelope with ua[1] reference, 3 envelope fixed 30/45 mV, 4 envelope fixed 60/90 mV, 5 missing-pulse OR envelope adaptive, 6 / 7 missing-pulse AND envelope fixed low / high |
| {uio[7], uio[4:2]} TM_SEL | test mux on ua[1]: 0 off, 1 vt, 2 vcm, 3 nb, 4 pb, 5 a2p, 6 hp, 7 env, 8 thr, 9 vz, 10 thl, 11 ecmp, 12-15 off; forced off while PSEL = 2 |
| uio[5] TM_BYP | 0 buffered, 1 direct |
| ui[3:2] FDT_TRIM, ui[7:5] UID_CFG | response-time trim (cycles); UID byte 6 = 0x30 + ui[7:5] (101 gives 0x35) |
| uo[7:5] STATE, uo[4] RX_BAD, uo[3] RX_OK, uo[2] PAUSE_MON, uo[1] CLK_MON, uo[0] LM_OUT | state, frame toggles, AFE pause (selected by PSEL), core clock / 2, load modulation |

CLK_SRC, PAUSE_SRC and PSEL must only change while rst_n is low. All uio are inputs.

## How to test

1. **Digital only (no RF):** ui[0] = 1, uio[0] = 1. Drive clk with 13.56 MHz and ui[1] with ISO 14443A pauses
   (1 = carrier off), e.g. from the RP2040 or the Pico 2 W reader (`pico/host.py`). REQA (0x26, 7 bits) must give
   ATQA 44 00 on uo[0].
2. **Front end:** ui[0] = 0, uio[0] = 0. Apply a 13.56 MHz sine (10-600 mV pk around 0.9 V) through about
   1 kOhm to ua[0]; uo[1] shows the recovered clock / 2. Gate the sine off for 2-3 us: uo[2] must pulse. Repeat with
   PSEL = 1 at 0.3-0.6 V pk (envelope detector). TM_SEL 7 / 9 / 8 show env, vz and the active threshold on ua[1].
3. **External threshold (PSEL = 2):** first measure vz and env on the test mux, then drive ua[1] with a DC
   reference between them (0-1.8 V only; ua[1] must not float in this mode).
4. **With a reader:** antenna tank (e.g. 40x40 mm, 4 turns, ~1.3 uH, tuned to 13.56 MHz, loaded Q <= 12), ~1:10
   capacitive tap biased at 0.9 V and clamped to 0..1.8 V into ua[0], logic-level MOSFET + 150 Ohm across the tank
   from uo[0]. Use PSEL 0 at weak fields, PSEL 5 for weak and strong fields (PSEL 5 has no automatic FDT
   correction: at strong field set FDT_TRIM = 2). With ui[0] = 1 (continuous clock)
   feed clk from a 13.56 MHz oscillator.

## External hardware

Antenna coil + tuning capacitor + damping resistor, a capacitive tap with dual Schottky clamp to ua[0], a
logic-level N-MOSFET (plus series resistor) for load modulation on uo[0], optionally a 13.56 MHz oscillator on
clk and a DC reference / high-impedance meter on ua[1].
