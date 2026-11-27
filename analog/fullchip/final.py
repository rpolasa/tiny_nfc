import sys, glob, json, numpy as np, subprocess, orch, decode as dec
TEND = 4.45e-3
step = sys.argv[1]
if step == "gl1":     # reader windows (SPICE) + steady carrier elsewhere -> LM timing
    dirs = sorted(glob.glob("ch/r*"))
    bad, segs = orch.merge(dirs, TEND); print("non-alternating clk events:", bad)
    print(orch.gl(TEND, "p1")[-1200:])
    for r in dec.decode_lm("lm_p1.txt"): print(r["step"], ' '.join('%02X'%b for b in r["bytes"]), r["bytes"] == r["expect"], round(r["fdt_cycles"], 2))
elif step == "gl2":   # all SPICE windows -> final LM, compare with p1
    dirs = sorted(glob.glob("ch/*"))
    bad, segs = orch.merge(dirs, TEND); print("non-alternating clk events:", bad)
    print(orch.gl(TEND, "final")[-1500:])
    a = orch.lm_events("lm_p1.txt"); b = orch.lm_events("lm_final.txt")
    print("LM edges p1/final:", len(a), len(b))
    if len(a) == len(b):
        d = np.array([x[0] - y[0] for x, y in zip(a, b)]); same = all(x[1] == y[1] for x, y in zip(a, b))
        print("max |dt| LM p1 vs final (ns): %.3f  values identical: %s" % (np.abs(d).max()*1e9, same))
    for r in dec.decode_lm("lm_final.txt"): print(r["step"], ' '.join('%02X'%b for b in r["bytes"]), r["bytes"] == r["expect"], round(r["fdt_cycles"], 2))
