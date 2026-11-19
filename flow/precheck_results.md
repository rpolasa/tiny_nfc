# Tiny Tapeout precheck — tiny_nfc

Run 2026-11-19 on `gds/tt_um_rakesh_tiny_nfc.gds` (md5 7da368d15881d9e08fce867224a2229f) with
tt-support-tools `main` @ 0922544 (2026-11-19, incl. the new hvtp/nwell check), sky130A PDK
0536d02d875c8f67dd7cca3902ac457e62f20005 (same as the GitHub precheck action), Magic 8.3.623, KLayout 0.30.7.
The authoritative result is the `precheck` job of the `gds` workflow on GitHub.

| Check | Result |
|-----------|--------|
| Magic DRC | ✅ |
| KLayout FEOL | ✅ |
| KLayout BEOL | ✅ |
| KLayout offgrid | ✅ |
| KLayout pin label overlapping drawing | ✅ |
| KLayout zero area | ✅ |
| KLayout Checks | ✅ |
| Pin check | ✅ |
| Boundary check | ✅ |
| Power pin check | ✅ |
| Layer check | ✅ |
| Cell name check | ✅ |
| urpm/nwell check | ✅ |
| hvtp/nwell check | ✅ |
| Analog pin check | ✅ |
| Verilog syntax check | ✅ (run separately with yowasp-yosys) |

In case of failure, please reach out on [discord](https://tinytapeout.com/discord) for assistance.