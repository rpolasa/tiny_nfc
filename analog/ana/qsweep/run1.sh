#!/bin/bash
q=$1; a=$2; m=$3
cd /home/claude/v7/analog/ana
Q=$q AMPS=$a MODE=$m OUT=/home/claude/v7/analog/ana/qsweep/q${q}_a${a}_${m}.csv python3 corners_v7.py tt27 > /home/claude/v7/analog/ana/qsweep/q${q}_a${a}_${m}.log 2>&1
