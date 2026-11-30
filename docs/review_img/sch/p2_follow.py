from lib import *
d = schemdraw.Drawing(show=False)
VDD, VSS = 9.0, 0.0
rail(d, -4, 25, VDD, "VDD"); rail(d, -4, 25, VSS, "VSS")
# mid-rail reference
res(d, (-3, VDD), (-3, 4.5), "Rv1", "l = 86", side="right"); res(d, (-3, 4.5), (-3, VSS), "Rv2", "l = 86", side="right")
wire(d, (-3, 4.5), (-1.6, 4.5)); dot(d, (-3, 4.5)); cap(d, (-1.6, 4.5), (-1.6, VSS), "cv", "10/10 MOS", side="right")
lab(d, (-2.2, 4.85), "vcm", c="#b45309")
# input coupling
lab(d, (0.3, 7.0), "rf_in", ha="right", c="#b45309")
d.add(elm.Capacitor(scale=0.7).at((0.4, 7.0)).to((2.0, 7.0))); lab(d, (1.2, 7.6), "Cin 21x21 MIM", fs=8, c="#1d4ed8")
dot(d, (2.0, 7.0)); lab(d, (2.25, 6.75), "inp", ha="left", c="#b45309")
res(d, (2.0, 7.0), (2.0, 4.6), "Rin", "l = 57.33", side="right"); lab(d, (2.0, 4.3), "vcm", c="#b45309")
# peak follower + sink
ef = fet(d, "n", 5, VDD, "ef", "2/0.5", gate="L")
wire(d, (2.0, 7.0), (2.0, ef.gate[1]), ef.gate)
wire(d, ef.source, (5, 6.0)); dot(d, (5, 6.0)); lab(d, (4.7, 6.2), "env", ha="right", c="#b45309")
e0 = fet(d, "n", 5, 3.4, "e0", "1/2", gate="L"); wire(d, (5, 6.0), e0.drain)
wire(d, e0.gate, (e0.gate[0] - 0.5, e0.gate[1])); lab(d, (e0.gate[0] - 0.6, e0.gate[1]), "nb", ha="right", c="#b45309")
wire(d, e0.source, (5, VSS))
wire(d, (5, 6.0), (6.6, 6.0)); dot(d, (6.6, 6.0))
cap(d, (6.6, 6.0), (6.6, 2.2), "Ce", "30x30 MIM", side="right"); wire(d, (6.6, 2.2), (6.6, VSS))
res(d, (6.6, 6.0), (10, 6.0), "", ""); lab(d, (8.3, 6.6), "Re  l = 34.7", fs=8, c="#1d4ed8")
# vz replica
ez = fet(d, "n", 10, VDD, "ez", "2/0.5 x8", gate="L")
wire(d, ez.gate, (ez.gate[0] - 0.5, ez.gate[1])); lab(d, (ez.gate[0] - 0.6, ez.gate[1]), "vcm", ha="right", c="#b45309")
wire(d, ez.source, (10, 6.0)); dot(d, (10, 6.0)); lab(d, (10.3, 6.25), "vz", ha="left", c="#b45309")
z0 = fet(d, "n", 10, 3.4, "z0", "1/2 x8", gate="L"); wire(d, (10, 6.0), z0.drain)
wire(d, z0.gate, (z0.gate[0] - 0.5, z0.gate[1])); lab(d, (z0.gate[0] - 0.6, z0.gate[1]), "nb", ha="right", c="#b45309")
wire(d, z0.source, (10, VSS))
wire(d, (10, 6.0), (11.4, 6.0)); cap(d, (11.4, 6.0), (11.4, 2.2), "Cz", "20x20 MIM", side="right"); wire(d, (11.4, 2.2), (11.4, VSS))
# vzl offset replica
el = fet(d, "n", 15, VDD, "el", "2/0.5 x2", gate="L")
wire(d, el.gate, (el.gate[0] - 0.5, el.gate[1])); lab(d, (el.gate[0] - 0.6, el.gate[1]), "vcm", ha="right", c="#b45309")
wire(d, el.source, (15, 6.0)); dot(d, (15, 6.0)); lab(d, (15.3, 6.25), "vzl", ha="left", c="#b45309")
l0 = fet(d, "n", 15, 3.4, "l0", "1/2 x8", gate="L"); wire(d, (15, 6.0), l0.drain)
wire(d, l0.gate, (l0.gate[0] - 0.5, l0.gate[1])); lab(d, (l0.gate[0] - 0.6, l0.gate[1]), "nb", ha="right", c="#b45309")
wire(d, l0.source, (15, VSS))
# fixed thresholds: Ibias/2 x R string on vzf
fp = fet(d, "p", 19, VDD, "", "", gate="L"); lab(d, (19.3, 8.6), "fp  1/2 p (Ibias/2)", ha="left", fs=8, c="#1d4ed8")
wire(d, fp.gate, (fp.gate[0] - 0.5, fp.gate[1])); lab(d, (fp.gate[0] - 0.6, fp.gate[1]), "pb", ha="right", c="#b45309")
ys = [7.5, 6.2, 4.9, 3.6, 2.3]; names = ["f90", "f60", "f45", "f30", "vzf"]
rn = [("Rf4", "l=3.05"), ("Rf3p||q", "2 x l=3.05"), ("Rf2p||q", "2 x l=3.05"), ("Rf1", "l=3.05")]
for i in range(4):
    res(d, (19, ys[i]), (19, ys[i + 1]), rn[i][0], rn[i][1], side="left")
for y, n in zip(ys, names):
    dot(d, (19, y)); lab(d, (19.3, y + 0.25), n, ha="left", c="#b45309")
zf0 = fet(d, "n", 19, 2.3, "", "", gate="L"); lab(d, (18.0, 1.9), "zf0  1/2 x10", ha="right", fs=8, c="#1d4ed8")
wire(d, zf0.gate, (zf0.gate[0] - 0.3, zf0.gate[1])); lab(d, (zf0.gate[0] - 0.4, zf0.gate[1] - 0.25), "nb", ha="right", c="#b45309")
wire(d, zf0.source, (19, VSS))
ezf = fet(d, "n", 23.5, VDD, "ezf", "2/0.5 x8", gate="L")
wire(d, ezf.gate, (ezf.gate[0] - 0.3, ezf.gate[1])); lab(d, (ezf.gate[0] - 0.35, ezf.gate[1] - 0.35), "vcm", ha="right", c="#b45309")
wire(d, ezf.source, (23.5, 2.3), (19, 2.3))
lab(d, (9.5, -0.9), "env follows the carrier peaks (ef charges Ce on each peak; e0 and Re to vz discharge it, so the droop is proportional to the amplitude).", fs=8.5)
lab(d, (9.5, -1.5), "vz: same follower at the same current density on vcm = env at zero amplitude.  vzl: 4x density = vz - n Vt ln 4 (about 54 mV).  Fixed taps: vzf + Ibias/2 x R.", fs=8.5)
d.save("p2_follow.png", dpi=150)
print("ok")
