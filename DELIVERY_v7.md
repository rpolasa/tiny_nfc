# tiny_nfc v7 delivery (30 Nov 2026)

Fresh implementation of tiny_nfc on the TT analog 2x2 footprint, built from the v6 delivery
(`tiny_nfc_2x2_delivery_v6/database/tiny_nfc`). Documents:
- Architecture: https://claude.ai/artifact/H1bMtfbYUWTEWyNSiUS851
- Design review (FMEA, results, signoff checklist): https://claude.ai/artifact/Hx1vLSUrAkgrtEEZ4Btzme

## Before running

1. Unpack next to the v6 delivery, e.g. `D:\MY\asic\improvements\tiny_nfc_v7\` (= /foss/designs/improvements/tiny_nfc_v7).
2. The **unchanged AFE macro v4 GDS** is included: it was copied from your v6 folder
   (`database/tiny_nfc/analog/layout/nfc_afe_ana/nfc_afe_ana.gds`) on 30 Nov and its md5 checked
   (421f79bd6ef8120878d947f8b6a8ffa2, the same as v4_md5.txt; gate 0 checks it again).
3. In the iic-osic-tools 2025.07 container: `cd <v7> && bash run_v7.sh 2>&1 | tee run_v7.log`
   Optional: `TT_PRECHECK=/path/to/tt-support-tools ./run_v7.sh` (precheck gate), `RUN_PEX=1` (re-run the
   post-layout envelope corners, 1-3 h depending on cores), `REBUILD_ENVPD=1` (regenerate the envelope macro
   instead of verifying it), `SKIP_HARDEN=1` (re-check an existing LibreLane run instead of hardening again).
   Gate order: 0 v4 views, 1 RTL, 2 envelope macro DRC/LVS/size, 4 tile harden + PDN stripes, 5 gate level,
   6 submission views + precheck, 7 post-layout envelope corners (last, so it never holds up the harden).
4. Submit v7 only on `ALL GATES PASS`; otherwise keep the v6 tile.
5. If an updated `analog/ana/res3/pex.csv` is sent after you started, copy it in and run
   `SKIP_HARDEN=1 bash run_v7.sh 2>&1 | tee run_v7b.log` (RTL + macro checks + re-check of the run + GL + gate 7).

## Operating notes (from the 30 Nov corner runs)

- PSEL 0 (missing-pulse, default) works over the whole range; it is the safe default.
- PSEL 1 / 2 (envelope alone, adaptive) needs >= 0.3 V pk at tt and cold corners and >= 0.4 V pk at 125 C; below
  that the envelope path is silent by design (no false pause), so the tag simply does not see pauses.
- PSEL 3 / 4 (fixed thresholds): PSEL 4 (60/90 mV) is for strong fields (>= 0.5 V pk); at 0.3 V its release lag
  is 7.5 cycles and the reply comes ~0.5 us late (FDT_TRIM can take up to 3 cycles off).
- PSEL 5 (OR) has no automatic FDT correction: at strong field set FDT_TRIM = 2 (ui[3:2] = 10).
- PSEL 1-4 take 2 cycles off the FDT automatically. Measured envelope release lag 1.5-4.3 cycles (PSEL 4 at 0.3 V:
  7.5); with the +1 cycle the PSEL 0 path already has, the reply is on time or late, never early. Late is
  trimmable with FDT_TRIM, early would not be.

## What changed vs v6

| Area | v6 | v7 |
| --- | --- | --- |
| Std-cell AFE (nfc_afe, nfc_res320k, nfc_cap1p) | fallback AFE | removed |
| Analog | macro v4 at (5, 4) inside the digital area | macro v4 (unchanged GDS/LEF) at (130, 8) + new envelope macro nfc_envpd at (224, 8); std-cell-free analog area |
| Pause detection | missing-pulse | + envelope: adaptive 0.4/0.6, external reference on ua[1], fixed 30/45 and 60/90 mV; OR / AND modes (PSEL 3 bits) |
| Core clock | recovered carrier (clk pin in emulation only) | CLK_SRC: carrier or clk pin, continuous |
| Receiver | | blanking during TX + 32 cycles; pause-width filter with the continuous clock; FDT -2 cycles for PSEL 1-4 |
| RW pages | 12 | 2 (digital x < 127 um + pocket above macro v4) |
| Pins | ui[0] MODE, uio[0] HYBRID, uio[1] AFE_SEL, ui[7:4] UID | ui[0] CLK_SRC, uio[0] PAUSE_SRC, {ui[4],uio[6],uio[1]} PSEL, {uio[7],uio[4:2]} TM_SEL, ui[7:5] UID |

## Status at hand-over (30 Nov 2026, 14:50 IST)

| Gate | Status |
| --- | --- |
| 0 v4 views | pass (GDS copied from v6, md5 checked) |
| 1 RTL | pass: core 7/7, top 9/9 (RW_PAGES = 2, FDT compensation 2 cycles) |
| 2 nfc_envpd | pass: magic DRC 0, netgen LVS unique, no property errors, 108 x 203.2 um |
| 4 tile, 5 GL, 6 precheck | to run in your container (LibreLane 3 cannot run in the design workspace) |
| 7 post-layout | pass on the delivered res3/pex.csv: tt, ss 125, ss -40, ff -40, fs at 0.6 and 0.3 V (10 points) |

Analog results (schematic, post-layout, Monte Carlo) and the risk list: design review, sections Analog review,
Verdict and Risks. `python3 analog/ana/summ_res3.py` prints every corner run as a table.
The Pico 2 W bench firmware still uses the v6 pin map (emulation now needs ui[0] = 1 AND uio[0] = 1).
