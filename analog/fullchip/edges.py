import numpy as np
def edges(t, x, thr):
    b = x > thr
    e = np.where(b[1:] != b[:-1])[0]
    te = t[e] + (thr - x[e]) * (t[e+1] - t[e]) / (x[e+1] - x[e])
    return te, b[e+1]
