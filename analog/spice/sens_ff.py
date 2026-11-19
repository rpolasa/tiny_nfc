import sys; sys.argv=[sys.argv[0], "none"]
import numpy as np
import corners as C
for amp in [0.020, 0.025]:
    t,clk,p,i = C.sim("ff", -40, 1.98, amp, 12, 1e-6, 1.5e-6, 9e-6)
    ce,_ = C.edges(t,clk); print(f"ff -40C 1.98V amp={amp*1e3:.0f}mV edges(0.5-1.5us)={int(np.sum(ce>0.5e-6))} (expect 27) false_pause={bool(p[t>0.5e-6].any())}", flush=True)
