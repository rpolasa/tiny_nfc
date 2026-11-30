from lib import *
d = schemdraw.Drawing(show=False)
def sw(a, b, ctl):
    d.add(elm.Switch(scale=0.8).at(a).to(b))
    lab(d, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.45), ctl, fs=8, c="#7c3aed")
VSS = 0.0
rail(d, 0, 22, VSS, "VSS")
# reference select
lab(d, (0.2, 9.0), "env", ha="right", c="#b45309"); sw((0.4, 9.0), (3.0, 9.0), "TG: thr_ext = 0")
lab(d, (0.2, 7.6), "ext = ua[1]", ha="right", c="#b45309"); sw((0.4, 7.6), (3.0, 7.6), "TG: thr_ext = 1")
wire(d, (3.0, 9.0), (4.5, 9.0)); wire(d, (3.0, 7.6), (3.6, 7.6), (3.6, 9.0)); dot(d, (3.6, 9.0))
dot(d, (4.5, 9.0)); lab(d, (4.5, 9.4), "dref", c="#b45309")
# divider
res(d, (4.5, 9.0), (4.5, 6.6), "Rka", "l = 277", side="left")
res(d, (4.5, 6.6), (4.5, 4.2), "Rkm", "l = 139", side="left")
res(d, (4.5, 4.2), (4.5, 1.8), "Rkb", "l = 277", side="left")
lab(d, (4.5, 1.4), "vzl", c="#b45309")
for y, n, c, x in ((6.6, "thh", "Ckh", 7.6), (4.2, "thl", "Ckl", 6.0)):
    dot(d, (4.5, y)); wire(d, (4.5, y), (x, y)); dot(d, (x, y)); lab(d, (4.1, y + 0.3), n, ha="right", c="#b45309")
    cap(d, (x, y), (x, 1.2), c, "30x30 MIM", side="right"); wire(d, (x, 1.2), (x, VSS))
# select buses
lab(d, (12.6, 9.6), "td (detect)", c="#b45309"); lab(d, (15.6, 9.6), "tr (release)", c="#b45309")
wire(d, (12.6, 9.2), (12.6, 2.0)); wire(d, (15.6, 9.2), (15.6, 2.0))
src_td = [("thl", 8.6, "th_ad"), ("f30", 7.4, "th_fl"), ("f60", 6.2, "th_fh")]
src_tr = [("thh", 5.0, "th_ad"), ("f45", 3.8, "th_fl"), ("f90", 2.6, "th_fh")]
for n, y, c in src_td:
    lab(d, (8.8, y), n, ha="right", c="#b45309"); sw((9.0, y), (11.6, y), c); wire(d, (11.6, y), (12.6, y)); dot(d, (12.6, y))
for n, y, c in src_tr:
    lab(d, (8.8, y), n, ha="right", c="#b45309"); sw((9.0, y), (11.6, y), c); wire(d, (11.6, y), (12.6 - 0.0, y))
    d.add(elm.Line().at((12.6, y)).to((15.6, y)).color("#000")); dot(d, (15.6, y))
# note: the tr lines cross td without a dot (no connection)
for n, y, c in src_tr:
    d.add(elm.Line().at((12.45, y)).to((12.75, y)).color("white").linewidth(3))
    d.add(elm.Arc2(k=.5).at((12.4, y)).to((12.8, y)))
# hysteresis
wire(d, (12.6, 2.0), (12.6, 1.2), (16.8, 1.2)); sw((16.8, 1.2), (19.2, 1.2), "TG: pzb (no pause)")
wire(d, (15.6, 2.0), (15.6, 1.6)); wire(d, (15.6, 1.6), (16.4, 1.6), (16.4, 3.4), (16.8, 3.4)); sw((16.8, 3.4), (19.2, 3.4), "TG: pz (in a pause)")
wire(d, (19.2, 1.2), (20.2, 1.2), (20.2, 3.4), (19.2, 3.4)); dot(d, (20.2, 2.3)); wire(d, (20.2, 2.3), (21.4, 2.3))
lab(d, (21.6, 2.3), "thr  -> comparator", ha="left", c="#b45309")
lab(d, (8, -0.9), "Adaptive (th_ad): the averaged divider of dref (env, or ua[1] when PSEL = 2) down to vzl, 3 us time constant.  Fixed (th_fl / th_fh): taps of the Ibias x R string.", fs=8.5)
lab(d, (8, -1.5), "Hysteresis: while there is no pause thr = td (the lower, detect level); once pause_env is high thr = tr (the higher, release level).", fs=8.5)
d.save("p3_thr.png", dpi=150); print("ok")
