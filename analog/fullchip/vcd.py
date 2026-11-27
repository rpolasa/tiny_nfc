"""minimal VCD reader -> {name: (times_s, values_int)}; names relative to the DUT (tb_*.dut. stripped)"""
import numpy as np
def _norm(path):
    p = path.replace("\\", "")
    for pre in ("tb_full.dut.", "tb_rtl.dut.", "tb_full.", "tb_rtl."):
        if p.startswith(pre): return p[len(pre):]
    return p
def read_vcd(fn):
    ids = {}; data = {}; t = 0; scale = 1e-12; scope = []
    with open(fn) as f:
        for line in f:
            if line.startswith("$timescale"):
                ts = line.split()[1] if len(line.split()) > 2 else f.readline().strip()
                scale = {"1ps": 1e-12, "1ns": 1e-9, "1fs": 1e-15}.get(ts, 1e-12)
            elif line.startswith("$scope"):
                scope.append(line.split()[2])
            elif line.startswith("$upscope"):
                scope.pop()
            elif line.startswith("$var"):
                p = line.split(); name = _norm(".".join(scope + [p[4]]))
                ids.setdefault(p[3], []).append(name); data[name] = ([], [])
            elif line.startswith("#"):
                t = int(line[1:]) * scale
            elif line[:1] in "01xz" and len(line.strip()) >= 2:
                v, i = line[0], line[1:].strip()
                for n in ids.get(i, []): data[n][0].append(t); data[n][1].append(1 if v == "1" else 0)
            elif line[:1] == "b":
                v, i = line[1:].split()
                for n in ids.get(i, []):
                    data[n][0].append(t); data[n][1].append(int(v.replace("x", "0").replace("z", "0"), 2))
    return {k: (np.array(a), np.array(b)) for k, (a, b) in data.items()}
