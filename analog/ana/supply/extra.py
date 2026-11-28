"""Follow-up supply runs: amplitude dependence of the ff -40 C weak-signal case, and the
macro-internal supply-route bound (RINT, env).  Usage: [RINT=50] python3 extra.py set"""
import sys, os, json
from multiprocessing import Pool
import supply as s
SETS = {
 "amp": [("weak", "ff-40", 27e-12, a) for a in (0.03, 0.05, 0.1, 0.2)] + [("weak", "ff125", 27e-12, 0.02), ("weak", "ff-40", 9e-12, 0.01)],
 "rint": [("loop", "tt27", 9e-12), ("loop", "ff-40", 9e-12), ("weak", "tt27", 9e-12, 0.02), ("weak", "ff-40", 9e-12, 0.02)],
}
def job(j):
    r = s.job(j); r["rint"] = s.RINT; return r
if __name__ == "__main__":
    with Pool(2) as p:
        res = p.map(job, SETS[sys.argv[1]], chunksize=1)
    with open(os.path.join(s.HERE, "supply_results.jsonl"), "a") as fh:
        for r in res: fh.write(json.dumps(r) + "\n")
