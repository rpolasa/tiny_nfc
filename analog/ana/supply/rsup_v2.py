"""Loop test (pause + carrier removed) with the re-routed (v2: split + wide) supply network, over the corners
that failed with the original routing."""
import os, json, sys
from multiprocessing import Pool
import rsup2 as R, supply as s
J = [("_v2", "ff", -40, 1.98, True), ("_v2", "ff", -40, 1.98, False), ("_v2", "tt", -40, 1.8, True), ("_v2", "ff", 27, 1.98, True),
     ("_v2", "ff", -40, 1.8, True), ("_v2", "tt", -40, 1.98, True), ("_v2", "tt", 27, 1.8, True), ("_v2", "ss", -40, 1.62, True)]
J3 = [("_v2", "ff", -40, 1.98, False), ("_v2", "tt", -40, 1.8, True), ("_v2", "ff", -40, 1.8, True)]
J4 = [("_v2", "ss", 125, 1.62, True), ("_v2", "ff", 125, 1.98, True), ("_v2", "sf", 27, 1.8, True), ("_v2", "fs", 27, 1.8, True)]
if __name__ == "__main__":
    if "J3" in sys.argv: J = J3
    if "J4" in sys.argv: J = J4
    with Pool(int(os.environ.get("NP", "2"))) as p:
        res = p.map(R.job, J, chunksize=1)
    with open(os.path.join(s.HERE, "supply_results.jsonl"), "a") as fh:
        for r in res: fh.write(json.dumps(r) + "\n")
