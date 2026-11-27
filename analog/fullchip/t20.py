import orch, json, os, time, numpy as np
j = dict(name="t20", dir="ch/t20", sim=(0.0, 12e-6), nom=(0.0, 12e-6), lm=None)
t = time.time(); orch.run_job(j); print("wall s", time.time() - t)
z = np.load("ch/t20/edges.npz"); ce, cv = z["ce"], z["cv"]
T = orch.T
r = ce[cv & (ce > 8e-6)]; f = ce[~cv & (ce > 8e-6)]
print("rise phase ns", np.mean((r % T)) * 1e9, np.std(r % T) * 1e9, "fall phase ns", np.mean(f % T) * 1e9, np.std(f % T) * 1e9, len(r))
print("pause edges", z["pe"], z["pv"])
