#!/usr/bin/env python3
"""Turn corners_v7.py log lines (key=value ...) into a CSV: python3 log2csv.py in.log out.csv"""
import csv, sys
rows = []
for ln in open(sys.argv[1]):
    if ln.startswith("corner="):
        rows.append(dict(kv.split("=", 1) for kv in ln.split()))
with open(sys.argv[2], "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), "rows")
