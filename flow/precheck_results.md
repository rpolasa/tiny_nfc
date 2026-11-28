# Tiny Tapeout precheck — tiny_nfc (2x2 analog build, AFE supply re-route)

Run 2026-11-28 on `gds/tt_um_rakesh_tiny_nfc.gds` (md5 3090f643829b0efb368b5619641326d6, LibreLane 3.0.14 run `final`)
with tt-support-tools `main` @ 0922544 (2026-11-19), sky130A PDK 0536d02d875c8f67dd7cca3902ac457e62f20005,
Magic 8.3.623, KLayout 0.30.7. `src/project.v` was supplied as `gds/tt_um_rakesh_tiny_nfc.v` for the power-pin and
Verilog checks, as the TT action does. The authoritative result is the `precheck` job of the `gds` workflow on GitHub.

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
| Verilog syntax check | ✅ |
