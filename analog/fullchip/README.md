# Full-chip co-simulation (2x2 build): one READ-ID transaction

The reader, the antenna board and the transistor-level AFE run in ngspice; the hardened gate-level netlist runs
in Icarus Verilog. The two meet only at the AFE outputs (`ana_clk`, `ana_pause`, forced into the netlist) and at
the load-modulation output (`uo[0]`), which drives the external MOSFET in SPICE.

- **Reader:** 100 % ASK driver, series-tuned coil, tau_r = 0.25 us, k = 0.05, 1.5 A/m at the tag.
- **Board:** 1.3 uH coil, Q = 10, 6 V TVS, 150 ohm + 3 ohm external LM switch with 15 ns delay, 10p/100p
  capacitive tap biased at 0.9 V, BAT54S clamp, TT pad path 500 ohm / 5 pF.
- **Chip:** `nfc_afe_ana` (schematic netlist, tt / 27 C / 1.8 V) with uio[1] = 0, i.e. the transistor-level AFE
  is selected. The std-cell AFE's input loading on ua[0] is modelled by its 0.9 pF coupling capacitor.

Flow (paths in `sysnet.py` point at the local model library):
1. `timeline.py`
2. `orch.py plan reader` and `orch.py run r*`
3. `final.py gl1`
4. `orch.py plan reply lm_p1.txt` and `orch.py run t*`
5. `final.py gl2`
6. `figs.py`

Between SPICE windows the steady carrier clock is synthesised with the phase measured by `t20.py`.

## Results (`reader_rx.txt`, `reply_metrics.txt`, `gl_final.log`, `fig/`)

- **Pauses:** 160/160 reader pauses detected, no false pause. pause_out rises 1.42 us after the driver
  switches off, which includes the field ring-down. All 205 reader bits were decoded by the gate-level core,
  with no Miller errors.
- **Replies:** 5/5 decoded by the reader from the coil current: 44 00 / 88 00 54 54 88 / 04 DA 17 /
  4E 46 43 3A 71 / 00 FE 51. No parity errors, 7.7 % modulation depth.
- **FDT:** 1172.67 and 1236.67 carrier cycles (ISO 1172 / 1236).
- **ua[0] swing:** 474 mV pk with LM off, 128 mV pk with LM on.
- **Clock during load modulation:** periods 0.97-1.02 cycles, no missing edges, vt stays at or below 0.31 V,
  pause_out stays at 0.
- **Convergence:** the LM edges from the first gate-level pass and the final pass agree within 1.5 ns, with
  identical values.
