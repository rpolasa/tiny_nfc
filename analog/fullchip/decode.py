import sys, json, numpy as np
sys.path.insert(0, "/home/claude/gh_tiny_nfc/model"); import iso14443a as iso
import orch
T = orch.T; TL = orch.TL

def frames_from_halves(halves):
    """halves: list of booleans per half-bit (True = subcarrier present). Returns data bits after SOF."""
    bits = []
    for k in range(0, len(halves) - 1, 2):
        h1, h2 = halves[k], halves[k+1]
        if h1 and not h2: bits.append(1)
        elif h2 and not h1: bits.append(0)
        else: break
    return bits

def bits_to_bytes(bits):
    out, perr = [], 0
    for i in range(0, len(bits) - 8, 9):
        b = sum(bits[i+k] << k for k in range(8)); out.append(b)
        if bits[i+8] != iso.odd_parity(b): perr += 1
    return out, perr

def decode_lm(lm_fn):
    ev = orch.lm_events(lm_fn); iv = orch.lm_on_intervals(ev)
    groups = [[iv[0]]]
    for x in iv[1:]:
        (groups.append([x]) if x[0] - groups[-1][-1][1] > 50e-6 else groups[-1].append(x))
    res = []
    for k, g in enumerate(groups):
        t_sof = g[0][0]; n = int(round((g[-1][1] - t_sof) / (64*T))) + 2
        halves = []
        for h in range(n):
            a, b = t_sof + h*64*T, t_sof + (h+1)*64*T
            halves.append(any(min(x1, b) - max(x0, a) > 2*T for x0, x1 in g))
        bits = frames_from_halves(halves)
        assert bits[0] == 1; data = bits[1:]
        by, perr = bits_to_bytes(data)
        last_end = TL[k]["pauses"][-1][1] * T
        fdt = (t_sof - last_end) / T
        exp_fdt = 1236 if TL[k]["bits"][-1] == 1 else 1172
        # subcarrier period check
        on = np.array([x1 - x0 for x0, x1 in g]) / T
        res.append(dict(step=TL[k]["name"], bytes=by, expect=TL[k]["reply"], parity_errors=perr,
                        fdt_cycles=fdt, fdt_iso=exp_fdt, t_sof_us=t_sof*1e6,
                        lm_on_cycles=(float(on.min()), float(on.max()))))
    return res

if __name__ == "__main__":
    for r in decode_lm(sys.argv[1]):
        ok = r["bytes"] == r["expect"]
        print(f"{r['step']:13s} {' '.join('%02X'%b for b in r['bytes']):16s} {'OK ' if ok else 'BAD'} par_err={r['parity_errors']} "
              f"FDT {r['fdt_cycles']:.2f} (ISO {r['fdt_iso']})  LM-on {r['lm_on_cycles'][0]:.2f}-{r['lm_on_cycles'][1]:.2f} cyc")
