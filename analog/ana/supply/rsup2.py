"""Where does the routed-supply self-oscillation appear (loop test, no carrier after 7 us)?
corners x VDD, with / without the digital load, and with the supply-wire R scaled (fix sizing)."""
import os, json, sys
from multiprocessing import Pool
import supply as s
L = "/home/claude/gh_tiny_nfc/analog/layout/nfc_afe_ana"
def job(j):
    tag, c, T, V, dig = j
    os.environ["AFE_FILE"] = f"{L}/nfc_afe_ana_rsup{tag}.spice"
    s.AFE = os.environ["AFE_FILE"]; s.ANAME = f"nfc_afe_ana_rsup{tag}"
    key = f"{c}{T}_{V}"; s.CORN[key] = (c, T, V)
    orig = s.rails
    if not dig:
        s.rails = lambda *a, **k: orig(*a, **{**k, "digital": False})
    try:
        r = s.t_loop(key, 9e-12)
    finally:
        s.rails = orig; r.update(rscale={"": 1, "_h": 0.5, "_q": 0.25, "_t": 0.1, "_v2": "v2"}[tag], digital=dig)
    print(json.dumps(r), flush=True); return r
J2 = [("", "ff", 27, 1.8, True), ("", "tt", -40, 1.8, True), ("", "tt", 0, 1.8, True), ("", "ff", 27, 1.8, False),
      ("", "tt", -40, 1.98, False), ("", "ff", 27, 1.98, True)]
J = [("", "ff", -40, 1.98, False), ("", "ff", -40, 1.8, True), ("", "ff", 27, 1.98, True), ("", "tt", -40, 1.98, True),
     ("", "fs", 27, 1.98, True), ("", "ff", 125, 1.98, True), ("_h", "ff", -40, 1.98, True), ("_q", "ff", -40, 1.98, True),
     ("", "tt", 27, 1.98, True), ("_t", "ff", -40, 1.98, True)]
if __name__ == "__main__":
    with Pool(2) as p:
        res = p.map(job, J2 if 'J2' in sys.argv else J, chunksize=1)
    with open(os.path.join(s.HERE, "supply_results.jsonl"), "a") as fh:
        for r in res: fh.write(json.dumps(r) + "\n")
