from blib import *
d = schemdraw.Drawing(show=False)
def ic(x, y, w, h, title, lins=(), routs=(), bots=(), tops=(), fc="#f4f4f2", lines=()):
    pins = [elm.IcPin(name=n, side="left", lblsize=8, anchorname=n) for n in lins[::-1]] + \
           [elm.IcPin(name=n, side="right", lblsize=8, anchorname=n) for n in routs[::-1]] + \
           [elm.IcPin(name=n, side="bot", lblsize=8, anchorname=n) for n in bots] + \
           [elm.IcPin(name=n, side="top", lblsize=8, anchorname=n) for n in tops]
    e = d.add(elm.Ic(pins=pins, size=(w, h), pinspacing=0.6).theta(0).at((x, y)).anchor("center").fill(fc))
    L(d, (x, y + h / 2 + 0.3), title, c=INST, fs=9.5)
    for i, s in enumerate(lines): L(d, (x, y - h / 2 - 0.35 - 0.38 * i), s, c=GREY, fs=7.5)
    return e
# ---------------- pins
pad(d, (0, 8.0), "ua[0] RF_IN"); pad(d, (0, 1.0), "ua[1] TEST / THR")
W(d, (0, 8.0), (1.0, 8.0)); D(d, (1.0, 8.0)); W(d, (1.0, 8.0), (1.0, 11.5), (1.6, 11.5)); W(d, (1.0, 8.0), (1.0, 5.0), (1.6, 5.0))
# ---------------- AFE macro v4 (frame)
d.add(elm.Ic(pins=[], size=(16.6, 6.2)).theta(0).at((10.0, 11.0)).anchor("center").fill("#eef3fb"))
L(d, (2.4, 13.75), "u_ana: nfc_afe_ana (macro v4, unchanged)", ha="left", c=INST, fs=10)
d.add(elm.Capacitor(scale=0.6).at((1.6, 11.5)).to((2.6, 11.5))); L(d, (2.1, 12.05), "Cin", c=INST, fs=8)
p1 = buf(d, (2.6, 11.5), "preamp 1", "16/1, gain 2.9"); p2 = buf(d, p1.out, "preamp 2", "8/0.5, gain 3")
hc = d.add(logic.Schmitt().theta(0).at(p2.out)); L(d, (hc.center[0], hc.center[1] + 0.75), "hyst. comp.", c=INST, fs=8.5); L(d, (hc.center[0], hc.center[1] - 0.75), "+/-57 mV", c=GREY, fs=8)
ota = buf(d, hc.out, "OTA", "5T"); st = d.add(logic.SchmittNot().theta(0).at(ota.out)); L(d, (st.center[0], st.center[1] + 0.75), "6T Schmitt", c=INST, fs=8.5)
iv = d.add(logic.Not().theta(0).at(st.out)); W(d, iv.out, (18.2, 11.5)); D(d, (17.6, 11.5)); net(d, (17.0, 11.85), "clk_out")
pd = ic(13.0, 9.0, 3.4, 1.4, "missing-pulse detector", ["ck, clk_out"], ["pause_out"], lines=["edge diff. reset RC timer vt"])
W(d, (17.6, 11.5), (17.6, 10.2), (11.0, 10.2), (11.0, pd.anchors["ck, clk_out"][1] if False else 9.0), (pd.absanchors["ck, clk_out"][0], 9.0))
tm = ic(5.6, 8.95, 2.8, 2.0, "7:1 test mux + buffer", ["tm_out", "tm_ext"], ["vt..hp (internal)"], bots=["tm_s1-7, buf/byp"])
W(d, pd.absanchors["pause_out"], (18.2, pd.absanchors["pause_out"][1]))
W(d, tm.absanchors["tm_out"], (0.6, tm.absanchors["tm_out"][1]), (0.6, 1.0), (0, 1.0)); D(d, (0.6, 1.0)); D(d, (0.6, 2.6))
# ---------------- envelope macro (frame)
d.add(elm.Ic(pins=[], size=(16.6, 5.0)).theta(0).at((10.0, 4.4)).anchor("center").fill("#eef3fb"))
L(d, (2.4, 6.6), "u_env: nfc_envpd (new in v7)", ha="left", c=INST, fs=10)
d.add(elm.Capacitor(scale=0.6).at((1.6, 5.0)).to((2.6, 5.0))); L(d, (2.1, 5.55), "Cin", c=INST, fs=8)
ef = buf(d, (2.6, 5.0), "peak follower", "env")
th = ic(8.9, 4.6, 2.6, 1.6, "threshold", ["env, vz, vzl", "ext"], ["thr"], lines=["adaptive / ext / fixed, hysteresis"])
W(d, ef.out, (6.6, 5.0), (6.6, th.absanchors["env, vz, vzl"][1]), th.absanchors["env, vz, vzl"])
W(d, (0.6, 2.6), (7.0, 2.6), (7.0, th.absanchors["ext"][1]), th.absanchors["ext"]); L(d, (2.6, 2.9), "ext (PSEL 2)", c=GREY, fs=8)
oc = d.add(elm.Opamp().theta(0).at((11.0, 5.0)).anchor("in1")); W(d, (6.6, 5.0), (6.6, 5.4)); net(d, (oc.in1[0] - 0.1, oc.in1[1]), "env", ha="right")
W(d, th.absanchors["thr"], (10.6, th.absanchors["thr"][1]), (10.6, oc.in2[1]), oc.in2)
L(d, (oc.center[0], oc.center[1] + 1.25), "comparator (lvt PMOS OTA)", c=INST, fs=8.5)
gs = d.add(logic.Not().theta(0).at(oc.out)); sc = d.add(logic.SchmittNot().theta(0).at(gs.out)); i4 = d.add(logic.Not().theta(0).at(sc.out)); L(d, (i4.center[0], i4.center[1] - 0.7), "2 inv", c=GREY, fs=8)
L(d, (gs.center[0], gs.center[1] - 0.7), "gain", c=GREY, fs=8); L(d, (sc.center[0], sc.center[1] - 0.7), "Schmitt", c=GREY, fs=8)
W(d, i4.out, (18.2, i4.out[1])); net(d, (17.0, i4.out[1] + 0.35), "pause_env")
tsub = ic(4.6, 3.2, 2.4, 0.8, "test sub-mux", [], ["tmx"], lines=[])
W(d, tsub.absanchors["tmx"], (6.4, tsub.absanchors["tmx"][1]), (6.4, 7.3), (3.4, 7.3), (3.4, tm.absanchors["tm_ext"][1]), tm.absanchors["tm_ext"])
L(d, (4.9, 7.55), "tmx -> tm_ext (slot 7)", c=GREY, fs=8)
# ---------------- digital: nfc_top
DX = 21.0
pm = ic(DX + 1.6, 8.6, 2.8, 2.9, "PSEL select", ["mp", "env", "mp OR env", "mp AND env"], ["afe_pause"], bots=["PSEL"], lines=[])
L(d, (DX + 1.6, 10.85), "0 mp, 1-4 env, 5 OR, 6/7 AND", c=GREY, fs=7.5)
W(d, (18.2, pd.absanchors["pause_out"][1]), (19.0, pd.absanchors["pause_out"][1]), (19.0, pm.absanchors["mp"][1]), pm.absanchors["mp"])
W(d, (18.2, i4.out[1]), (19.5, i4.out[1]), (19.5, pm.absanchors["env"][1]), pm.absanchors["env"])

ps = ic(DX + 5.6, 8.2, 2.4, 1.6, "PAUSE_SRC", ["afe_pause", "ui[1]"], ["core_pause"], bots=["uio[0]"])
W(d, pm.absanchors["afe_pause"], ps.absanchors["afe_pause"])
cm = ic(DX + 5.6, 11.6, 2.4, 1.6, "u_ckmux (mux2_2)", ["A0 ana_clk", "A1 clk pin"], ["core_clk"], bots=["S = ui[0]"])
W(d, (18.2, 11.5), (19.0, 11.5), (19.0, cm.absanchors["A0 ana_clk"][1]), cm.absanchors["A0 ana_clk"])
pad(d, (DX + 3.4, 13.4), "clk", ha="right"); W(d, (DX + 3.4, 13.4), (DX + 4.0, 13.4), (DX + 4.0, cm.absanchors["A1 clk pin"][1]), cm.absanchors["A1 clk pin"])
rs = ic(DX + 5.6, 14.6, 2.4, 1.2, "reset sync (2 flops)", ["rst_n"], ["crst_n"])
pad(d, (DX + 3.4, rs.absanchors["rst_n"][1]), "rst_n", ha="right"); W(d, (DX + 3.4, rs.absanchors["rst_n"][1]), rs.absanchors["rst_n"])
co = ic(DX + 11.4, 10.2, 4.6, 6.8, "nfc_core", ["clk", "rst_n", "pause", "cont", "fdt_trim", "uid_cfg"], ["lm", "state", "rx_ok", "rx_bad"],
        lines=[]); _ = (["nfc_rx: blanking (TX + 32 cycles), width filter,", "  modified-Miller decoder (130/194/300 cycles)", "deframer, CRC_A, anticollision, Type 2 FSM", "memory: 2 RW pages + ROM image; FDT timer", "nfc_tx: Manchester on fc/16 -> lm"])
W(d, cm.absanchors["core_clk"], (DX + 7.5, cm.absanchors["core_clk"][1]), (DX + 7.5, co.absanchors["clk"][1]), co.absanchors["clk"])
W(d, rs.absanchors["crst_n"], (DX + 7.9, rs.absanchors["crst_n"][1]), (DX + 7.9, co.absanchors["rst_n"][1]), co.absanchors["rst_n"])
W(d, ps.absanchors["core_pause"], (DX + 8.3, ps.absanchors["core_pause"][1]), (DX + 8.3, co.absanchors["pause"][1]), co.absanchors["pause"])
cf = ic(DX + 5.6, 4.6, 3.0, 2.6, "config decode", ["ui[0]", "ui[3:2]", "ui[7:5]", "PSEL, TM_SEL"], ["cont", "fdt_adj", "uid", "selects"], lines=["fdt_adj = FDT_TRIM + 2 (PSEL 1-4)", "th_ad/fl/fh, thr_ext, tm_s1-7, s_*"])
for (a, b), xx in zip((("cont", "cont"), ("fdt_adj", "fdt_trim"), ("uid", "uid_cfg")), (8.7, 9.0, 9.3)):
    W(d, cf.absanchors[a], (DX + xx, cf.absanchors[a][1]), (DX + xx, co.absanchors[b][1]), co.absanchors[b])
W(d, cf.absanchors["selects"], (DX + 7.4, cf.absanchors["selects"][1]), (DX + 7.4, 1.6), (18.2, 1.6))
L(d, (19.4, 1.25), "to both macros: th_*, thr_ext, tm_s1-7, tm_buf / tm_byp, s_*", c=GREY, fs=7.5)
# outputs
ox = DX + 16.0
outs = [("lm", "uo[0] LM_OUT (ext. MOSFET gate)"), ("state", "uo[7:5] STATE"), ("rx_ok", "uo[3] RX_OK (toggle)"), ("rx_bad", "uo[4] RX_BAD (toggle)")]
for a, t in outs:
    W(d, co.absanchors[a], (ox, co.absanchors[a][1])); pad(d, (ox + 0.05, co.absanchors[a][1]), t, ha="left")
D(d, (DX + 7.5, cm.absanchors["core_clk"][1])); W(d, (DX + 7.5, cm.absanchors["core_clk"][1]), (DX + 7.5, 13.6), (ox, 13.6)); pad(d, (ox + 0.05, 13.6), "uo[1] CLK_MON (core_clk / 2)", ha="left")
D(d, (DX + 3.6, pm.absanchors["afe_pause"][1])); W(d, (DX + 3.6, pm.absanchors["afe_pause"][1]), (DX + 3.6, 6.35), (ox, 6.35)); pad(d, (ox + 0.05, 6.35), "uo[2] PAUSE_MON (afe_pause)", ha="left")
for i, t in enumerate(["nfc_core:  nfc_rx: blanking (TX + 32 cycles), 2-cycle width filter,", "  modified-Miller decoder (130 / 194 / 300 cycles)", "  deframer, CRC_A, anticollision, Type 2 state machine", "  memory 2 RW pages + ROM image; FDT timer 1172/1236 - 4 - fdt_adj", "  nfc_tx: Manchester on the fc/16 subcarrier -> lm"]):
    L(d, (DX + 9.2, 5.5 - 0.42 * i), t, ha="left", c=GREY, fs=7.5)
L(d, (21, 16.4), "tiny_nfc v7: pins -> analog macros -> digital (block level)", fs=13)
d.save("top_block.png", dpi=130); print("ok")
