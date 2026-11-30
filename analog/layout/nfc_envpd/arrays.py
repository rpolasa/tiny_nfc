"""Matched arrays of the nfc_envpd layout: each array = rows of instance names (flattened, '.' separated);
every row starts and ends with a dummy (XDM<array><row><l|r>), same device type and size as its row.
gen_nfc_envpd.py adds the dummies to the schematic (all terminals on the bulk rail) so LVS sees them."""
N, P, NL, PL = "n", "p", "nl", "pl"
ARRAYS = {
 # name: (type, W, L, rows)
 # constant-gm bias: 3x3 common centroid (b1 in the middle); PMOS mirror row with the comparator tail and the
 # gain-stage load (same device, same row: tail and load currents track Ibias)
 "bn":   (N, 4, 2,   [["Xb2_0", "Xb2_1", "Xb2_2"], ["Xb2_3", "Xb1", "Xb2_4"], ["Xb2_5", "Xb2_6", "Xb2_7"]]),
 "bp":   (P, 2, 2,   [["Xet_0", "Xb3", "Xb4", "Xet_1"], ["Xg2_0", "Xg2_1"]]),
 # peak follower in the centre of its 8 replicas (vz): 3x3 common centroid -> env - vz at zero amplitude
 "fol":  (N, 2, 0.5, [["Xez_0", "Xez_1", "Xez_2"], ["Xez_3", "Xef", "Xez_4"], ["Xez_5", "Xez_6", "Xez_7"]]),
 # offset replica (vzl, 2 units) in the centre of the fixed-threshold replica (vzf, 8 units)
 "folf": (N, 2, 0.5, [["Xezf_0", "Xezf_1", "Xel_0", "Xezf_2", "Xezf_3"], ["Xezf_4", "Xezf_5", "Xel_1", "Xezf_6", "Xezf_7"]]),
 # follower sinks: e0 in the centre of the 8 vz sinks (3x3), then the vzl and vzf sinks
 "snkz": (N, 1, 2,   [["Xz0_0", "Xz0_1", "Xz0_2"], ["Xz0_3", "Xe0", "Xz0_4"], ["Xz0_5", "Xz0_6", "Xz0_7"]]),
 "snkl": (N, 1, 2,   [["Xl0_0", "Xl0_1", "Xl0_2", "Xl0_3"], ["Xl0_4", "Xl0_5", "Xl0_6", "Xl0_7"]]),
 "snkf": (N, 1, 2,   [["Xzf0_0", "Xzf0_1", "Xzf0_2", "Xzf0_3", "Xzf0_4"], ["Xzf0_5", "Xzf0_6", "Xzf0_7", "Xzf0_8", "Xzf0_9"]]),
 # comparator input pair and mirror
 "cmp":  (PL, 8, 2,  [["Xe1", "Xe2"]]),
 "cml":  (N, 4, 2,   [["Xe3", "Xe4"]]),
}
def dummy(a, r, s): return f"XDM{a}{r}{s}"
def full_rows(a):
    t, W, L, rows = ARRAYS[a]
    return [[dummy(a, i, "l")] + row + [dummy(a, i, "r")] for i, row in enumerate(rows)]
