#!/bin/bash
# Map the AFE pause window at the shortest ISO pause (2.06 us): pin amplitude x reader Q, floor 0 / 2 %.
cd "$(dirname "$0")"
echo "== 2.06 us pause: amp 0.05/0.1/0.2 V x QR 10/15/20, floor 0/2 % ==" | tee iso_map.log
for a in 0.05 0.1 0.2; do for q in 10 15 20; do
  AMP=$a QR=$q TP_US=2.06 FLOORS_PCT="0 2" OUT=resid_iso_a${a}_q$q.csv python3 resid_tm.py tt27
done; done | tee -a iso_map.log
echo DONE
