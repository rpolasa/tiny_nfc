"""Matched arrays of the v2 nfc_afe_ana layout: each array = rows of instance names (flattened, '.' separated);
every row starts and ends with a dummy (XDM<array><row><l|r>), same device type and size as its row."""
N, P, NL, PL = "n", "p", "nl", "pl"
ARRAYS = {
 # name: (type, W, L, rows)
 "p1":  (N, 16, 1,   [["Xp1.Xi1", "Xp1.Xi2"]]),
 "tp1": (N, 4, 2,    [["Xp1.Xt"]]),
 "p2":  (N, 8, 0.5,  [["Xp2.Xi1", "Xp2.Xi2"]]),
 "tp2": (N, 4, 2,    [["Xp2.Xt"]]),
 "hc":  (N, 4, 0.5,  [["Xh.Xx1", "Xh.Xi1", "Xh.Xi2", "Xh.Xx2"]]),
 "thc": (N, 4, 2,    [["Xh.Xt1", "Xh.Xt2"]]),
 "oti": (N, 4, 0.5,  [["Xc1", "Xc2"]]),
 "otl": (P, 2, 0.5,  [["Xc3", "Xc4"]]),
 "tot": (N, 4, 2,    [["Xct"]]),
 "bn":  (N, 4, 2,    [["Xb2_0", "Xb2_1", "Xb2_2"], ["Xb2_3", "Xb1", "Xb2_4"], ["Xb2_5", "Xb2_6", "Xb2_7"]]),
 "bp":  (P, 2, 2,    [["Xb3", "Xb4"]]),
 "bnt": (N, 4, 2,    [["Xbuf.Xnt"]]),
 "bpt": (P, 2, 2,    [["Xbuf.Xpt"]]),
 "bn12": (NL, 4, 0.5, [["Xbuf.Xn1", "Xbuf.Xn2"]]),
 "bn34": (PL, 2, 1,  [["Xbuf.Xn3", "Xbuf.Xn4"]]),
 "bp12": (PL, 4, 0.5, [["Xbuf.Xp1", "Xbuf.Xp2"]]),
 "bp34": (N, 2, 1,   [["Xbuf.Xp3", "Xbuf.Xp4"]]),
}
def dummy(a, r, s): return f"XDM{a}{r}{s}"
def full_rows(a):
    t, W, L, rows = ARRAYS[a]
    return [[dummy(a, i, "l")] + row + [dummy(a, i, "r")] for i, row in enumerate(rows)]
