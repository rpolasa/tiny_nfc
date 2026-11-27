import numpy as np
def read_raw(fn):
    with open(fn, "rb") as f:
        hdr = {}; names = []
        while True:
            line = f.readline().decode("latin1")
            if line.startswith("Variables:"):
                nv = int(hdr["No. Variables"])
                for _ in range(nv):
                    parts = f.readline().decode("latin1").split()
                    names.append(parts[1])
            elif line.startswith("Binary:"):
                break
            elif ":" in line:
                k, v = line.split(":", 1); hdr[k.strip()] = v.strip()
        npnt = int(hdr["No. Points"]); nv = len(names)
        a = np.fromfile(f, dtype=np.float64, count=npnt*nv).reshape(npnt, nv)
    return {n: a[:, i] for i, n in enumerate(names)}
