from blib import *
d = schemdraw.Drawing(show=False)
Y = 10.0
pad(d, (0, Y), "ua[0] / rf_in")
d.add(elm.Capacitor(scale=0.8).at((0.1, Y)).to((2.2, Y))); L(d, (1.15, Y + 0.65), "Cin 21x21 MIM", c=INST, fs=8.5)
D(d, (2.2, Y)); net(d, (2.25, Y + 0.35), "inp")
d.add(elm.Resistor(scale=0.6).at((2.2, Y)).to((2.2, Y - 2.2))); L(d, (2.5, Y - 1.1), "Rin", ha="left", c=INST, fs=8.5); net(d, (2.2, Y - 2.5), "vcm", ha="left")
W(d, (2.2, Y), (3.0, Y)); f = buf(d, (3.0, Y), "ef  peak follower", "NMOS source follower")
W(d, f.out, (7.0, Y)); D(d, (7.0, Y)); net(d, (7.05, Y + 0.35), "env")
cap_down(d, (7.0, Y), 2.0, "Ce 30x30", side="left")
W(d, (7.0, Y), (8.6, Y)); D(d, (8.6, Y)); isrc_down(d, (8.6, Y), 2.2, "e0 sink (nb)")
W(d, (8.6, Y), (10.4, Y)); D(d, (10.4, Y))
d.add(elm.Resistor(scale=0.6).at((10.4, Y)).to((10.4, 6.2))); L(d, (10.1, 8.6), "Re", ha="right", c=INST, fs=8.5)
# replicas
rows = ((6.2, "ez  vz replica x8", "same current density as ef", "vz"), (3.4, "el  vzl replica", "4x density: vz - nVt ln4 (~54 mV)", "vzl"), (0.6, "ezf  vzf replica x8", "floor of the fixed taps", "vzf"))
for yy, t, s_, n in rows:
    net(d, (2.85, yy), "vcm", ha="right"); W(d, (2.9, yy), (3.0, yy)); b = buf(d, (3.0, yy), t, s_)
    W(d, b.out, (7.0, yy)); D(d, (7.0, yy)); net(d, (7.05, yy + 0.35), n)
    isrc_down(d, (7.0, yy), 1.5, "sink (nb)")
W(d, (7.0, 6.2), (10.4, 6.2)); D(d, (10.4, 6.2))
# fixed-tap string
W(d, (7.0, 0.6), (9.4, 0.6)); x = 9.4
for t in ("f30", "f45", "f60", "f90"):
    d.add(elm.Resistor(scale=0.5).at((x, 0.6)).to((x + 1.5, 0.6))); x += 1.5; D(d, (x, 0.6)); net(d, (x - 0.2, 1.0), t)
d.add(elm.SourceI().at((x, 3.6)).down().length(3.0)); vdd(d, (x, 3.6)); L(d, (x + 0.55, 2.1), "fp: Ibias/2 (pb)", ha="left", c=INST, fs=8.5)
L(d, (11.6, -0.5), "f30 / f45 / f60 / f90 = vzf + Ibias/2 x R", c=GREY, fs=8)
# reference select + divider
W(d, (10.4, Y), (11.4, Y)); d.add(elm.Switch(scale=0.7).at((11.4, Y)).to((12.8, Y))); L(d, (12.1, Y + 0.6), "thr_ext = 0", c="#7c3aed", fs=8)
pad(d, (11.4, Y - 2.6), "ua[1] / ext"); d.add(elm.Switch(scale=0.7).at((11.45, Y - 2.6)).to((12.8, Y - 2.6))); L(d, (12.1, Y - 2.0), "thr_ext = 1", c="#7c3aed", fs=8)
W(d, (12.8, Y - 2.6), (13.2, Y - 2.6), (13.2, Y)); W(d, (12.8, Y), (14.0, Y)); D(d, (13.2, Y)); D(d, (14.0, Y)); net(d, (14.05, Y + 0.35), "dref")
yk = Y
for nm, t, c in (("Rka", "thh", "Ckh"), ("Rkm", "thl", "Ckl")):
    d.add(elm.Resistor(scale=0.6).at((14.0, yk)).to((14.0, yk - 1.9))); L(d, (13.7, yk - 0.95), nm, ha="right", c=INST, fs=8.5); yk -= 1.9
    D(d, (14.0, yk)); W(d, (14.0, yk), (15.0, yk)); cap_down(d, (15.0, yk), 1.0, c, side="right"); net(d, (14.05, yk + 0.35), t)
d.add(elm.Resistor(scale=0.6).at((14.0, yk)).to((14.0, yk - 1.9))); L(d, (13.7, yk - 0.95), "Rkb", ha="right", c=INST, fs=8.5)
net(d, (14.0, yk - 2.2), "vzl")
L(d, (14.6, 11.5), "thh = vzl + 0.6 (dref - vzl),  thl = vzl + 0.4 (dref - vzl), averaged ~3 us", c=GREY, fs=8)
# select muxes + hysteresis
md = mux(d, (18.2, 7.6), ["thl", "f30", "f60"], "td", "th_*", title="detect level (one-hot TGs)")
mr = mux(d, (18.2, 3.2), ["thh", "f45", "f90"], "tr", "th_*", title="release level")
mh = mux(d, (22.0, 5.4), ["td", "tr"], "thr", "pz", title="hysteresis")
W(d, md.td, (20.2, md.td[1]), (20.2, mh.td[1]), mh.td); W(d, mr.tr, (20.6, mr.tr[1]), (20.6, mh.tr[1]), mh.tr)
L(d, (22.0, 3.6), "no pause: thr = td", c=GREY, fs=8); L(d, (22.0, 3.2), "in a pause: thr = tr", c=GREY, fs=8)
# comparator chain
o = d.add(elm.Opamp(leads=True).theta(0).at((24.4, 8.8)).anchor("in1"))
net(d, (o.in1[0] - 0.1, o.in1[1]), "env", ha="right")
W(d, mh.thr, (23.9, mh.thr[1]), (23.9, o.in2[1]), o.in2)
L(d, (o.center[0], o.center[1] + 1.45), "comparator: lvt PMOS 5T OTA", c=INST, fs=8.5); L(d, (o.center[0], o.center[1] - 1.4), "ecmp high when env < thr", c=GREY, fs=8)
D(d, o.out); net(d, (o.out[0] - 0.1, o.out[1] + 0.4), "ecmp")
g = buf(d, o.out, "g1  CS gain", "inverting", inv=True)
s = d.add(logic.SchmittNot().theta(0).at(g.out)); L(d, (s.center[0], s.center[1] + 0.75), "6T Schmitt", c=INST, fs=8.5)
W(d, s.out, (s.out[0] + 0.6, s.out[1])); P = (s.out[0] + 0.6, s.out[1]); D(d, P); net(d, (P[0] - 0.1, P[1] + 0.4), "pz")
i1 = d.add(logic.Not().theta(0).at(P)); W(d, i1.out, (i1.out[0] + 0.5, i1.out[1])); net(d, (i1.out[0] - 0.1, i1.out[1] + 0.4), "pzb")
i2 = d.add(logic.Not().theta(0).at((i1.out[0] + 0.5, i1.out[1]))); W(d, i2.out, (i2.out[0] + 0.5, i2.out[1]))
pad(d, (i2.out[0] + 0.55, i2.out[1]), "pause_env (1 = pause)  to nfc_top", ha="left")
W(d, P, (P[0], 4.0), (mh.pz[0], 4.0), mh.pz); L(d, (P[0] - 2.5, 3.65), "pz: hysteresis select", c=GREY, fs=8)
# test sub-mux and bias
mt = mux(d, (37.5, 2.4), ["env", "thr", "vz", "thl", "ecmp"], "tmx", "s_*", title="test sub-mux (TGs)")
W(d, mt.tmx, (mt.tmx[0] + 0.5, mt.tmx[1])); pad(d, (mt.tmx[0] + 0.55, mt.tmx[1]), "tmx to u_ana.tm_ext (slot 7), then ua[1]", ha="left")
box(d, 27.0, 0.9, 5.4, 1.9, "constant-gm bias + start-up", ["Ibias = n Vt ln(8) / Rb, ~2.2 uA at tt", "nb: all sinks    pb: tail et, load g2, fp"])
L(d, (18, 12.4), "nfc_envpd: envelope pause detector, block level", fs=13)
d.save("env_block.png", dpi=140); print("ok")
