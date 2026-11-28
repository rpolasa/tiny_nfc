"""Supply tests on the flat netlist (ideal supply) vs the flat netlist with the routed VDD/VSS wire network.
Usage: AFE_FILE=... AFE_NAME=... python3 rsup_run.py tag"""
import sys, os, json
from multiprocessing import Pool
import supply as s
J = [("loop", "tt27", 9e-12), ("loop", "ff-40", 9e-12), ("loop", "ss-40", 9e-12), ("weak", "ff-40", 9e-12, 0.02)]
def job(j):
    r = s.job(j); r["afe"] = s.ANAME; return r
if __name__ == "__main__":
    with Pool(2) as p:
        res = p.map(job, J, chunksize=1)
    with open(os.path.join(s.HERE, "supply_results.jsonl"), "a") as fh:
        for r in res: fh.write(json.dumps(r) + "\n")
