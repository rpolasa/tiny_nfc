# Supply integrity of nfc_afe_ana on the shared VDPWR / VGND rails

The analog macro and the digital core share VDPWR / VGND inside the 2x2 tile (the AFE uses 1.8 V devices,
so VAPWR is not an option). These runs check what the digital switching and the macro's own supply wiring do to
the clock recovery and the pause detector.

## Model (`supply.py`)

- Per rail: ideal board supply -> 2 nH (bond wire + pin) -> 1.8 ohm (TT 1v8 power gate ~0.77 ohm + tile PDN) ->
  on-chip node, with ~25 pF of decap (the tile's 3665 x decap_3, ESR 1 ohm).
- Digital core: a 3-stage buffer driven by clk_out switching 9 pF (P = C V^2 f matches the 0.56 mW signoff
  power at 20 MHz) or 27 pF (3x, pessimistic).
- The RF source is referenced to board ground, so VSS bounce appears on the input.
- Macro-internal supply wires: `../../layout/nfc_afe_ana/supply_r.py` turns the routed DEF (VDD / VSS
  segments, NDR widths, single-cut vias, the met3 edge strap as a resistive bar landing on the PDN stripes) into
  a resistor network. `mk_rnet.py` stitches it into the flat LVS-reference netlist, so every device's VDD / VSS
  terminal sits on its own node (`nfc_afe_ana_rsup*.spice`).

Tests: `loop` (strong carrier, ISO pause, then carrier removed for good: the pause must be detected and the clock
must stay quiet), `weak` (20 mV carrier), `inject` (50 mV sine on VDD, 1-100 MHz), `ramp` (VDD 0 -> VDD in
1 us / 10 us / 1 ms).

## Finding: the first layout oscillated in pauses

The first macro routed VDD / VSS as minimum-width signal nets. Each rail reached its strap at **one point**, with
100-300 ohm to the devices. The clk_out driver shared 90-200 ohm with the preamps and the bias. The original
post-layout runs used C-only extraction, so that wire R was never simulated.

Loop test with that network (digital load 9 pF):

| corner | ideal internal rails | first routing |
|---|---|---|
| tt 27 C 1.8 V | pass | pass, margin 0.59 us |
| tt 0 C 1.8 V | | pass, 0.58 us |
| tt -40 C 1.8 V | | marginal: 0.09 us, pause not released |
| tt -40 C 1.98 V | | fails: self-oscillation |
| ff 27 C 1.98 V | | fails: false edges, release 3.6 us late |
| ff -40 C 1.8 V | | fails: self-oscillation |
| ff -40 C 1.98 V | pass, 0.31 us | fails: self-oscillation (also with no digital load) |

Scaling the wire R: 1/2 and 1/4 still fail at ff -40 C 1.98 V, 1/10 passes.

## Fix (macro re-route, 2026-11-28)

`place.py` now routes two supply trees per rail: `*_D` for the switching blocks (clk / pause Schmitts, ck /
clk_out / pause_out drivers, edge differentiators, test mux and buffer) and `*_A` for everything else. Each tree
has its own pin segment on the edge strap. All four nets use a 3x-width NDR. `build.sh` then paints the full
straps and makes them the single VDD / VSS ports, so the macro interface is unchanged. Wire R shared between the
drivers and the analog blocks dropped from 90-200 ohm to under 1 ohm (strap only).

Loop test with the new network, digital load 9 pF: every corner passes.

| corner | margin (us) | release (ns) |
|---|---|---|
| tt 27 C 1.8 V | 0.58 | 0.5 |
| tt -40 C 1.8 V | 0.45 | 0.6 |
| tt -40 C 1.98 V | 0.27 | 0.4 |
| ff 27 C 1.98 V | 0.48 | 0.4 |
| ff -40 C 1.8 V | 0.41 | 0.4 |
| ff -40 C 1.98 V | 0.27 | 0.3 |
| ss -40 C 1.62 V | 0.53 | 0.9 |
| ss 125 C 1.62 V | 0.67 | 0.8 |
| ff 125 C 1.98 V | 0.60 | 0.4 |
| sf 27 C 1.8 V | 0.54 | 0.6 |
| fs 27 C 1.8 V | 0.50 | 0.5 |

Standard 7-corner sweep (`corners_tm.py`) on the new supply network: `../corners_rsup.csv`, margin 0.30-0.64 us.
On the new C extraction: `../corners_pex.csv`, margin 0.27-0.69 us (`../corners_pex_v1.csv` is the first layout).

## Other results (schematic AFE, `supply_results.jsonl`)

- 50 mV of VDD ripple at 1, 5, 13, 27, 50 and 100 MHz: no false clock without a carrier, no false pause with a
  20 mV carrier (tt 27 C, ss -40 C).
- Digital-core ripple on the rail: 65-290 mV p-p. With a 20 mV carrier the clock edges stay complete. The one
  exception is ff -40 C with the 3x (27 pF) digital load: 62 edges for 41, which is gone at 30 mV and above.
- VDD ramps of 1 us, 10 us and 1 ms (no carrier): the bias starts at tt, ss -40 C and ff -40 C. With a carrier,
  the clock is valid by the time VDD reaches 90 %.
- Start-up leg Xs1-Xs3: at cold or high VDD (tt 1.98 V, ss / ff -40 C, fs 1.8 V), node st sits at 0.6-0.8 V
  instead of near 0, so Xs3 stays partly on and adds current to pb. Every corner, MC and supply run already
  includes this. It is noted for a later revision (weaker Xs1 or stronger Xs2), not fixed.

Re-run: `MODEL_LIB=/home/claude/rev/lib/{c}_tm.lib.spice python3 supply.py`, then `rsup2.py` (first
routing), `rsup_v2.py [J3|J4]` (new routing). All results, tagged by set, are in `supply_results.jsonl`.
