#!/bin/bash
# Reader ring-down / residual-field runs for nfc_afe_ana (tt27). Logs to analog/ana/rc522_like.log, rd_q_2p06.log
cd "$(dirname "$0")"
echo "== RC522-like pause (QR=30, 2.88 us), pin amplitude 0.6 / 0.2 / 0.1 V, floor 0/2/4 % ==" | tee rc522_like.log
for a in 0.6 0.2 0.1; do AMP=$a QR=30 TP_US=2.88 FLOORS_PCT="0 2 4" OUT=resid_rc522_a$a.csv python3 resid_tm.py tt27; done | tee -a rc522_like.log
echo "== shortest ISO pause (2.06 us), reader Q 0/10/15/25, no floor, 0.6 V ==" | tee rd_q_2p06.log
for q in 0 10 15 25; do QR=$q TP_US=2.06 FLOORS_MV=0 OUT=resid_q$q.csv python3 resid_tm.py tt27; done | tee -a rd_q_2p06.log
echo DONE
