#!/bin/bash
# Host-side verification of the stage P firmware (no hardware needed).
#   0. 1.1 slot generator == 1.0 per-bit one sim/test_slots.c
#   1. C port vs model, frame level           sim/test_codec.py
#   2. host.py against a fake Pico            sim/test_host.py
#   3. PIO machine code + C port at 150 MHz   sim/test_p1_sim.py --sweep
#   4. C port == RTL (cocotb, 1200 frames)    test/test_cport.py   (needs iverilog + cocotb)
set -e
cd "$(dirname "$0")/.."
mkdir -p sim/build && gcc -O2 -Wall -Wextra -o sim/build/test_slots sim/test_slots.c && sim/build/test_slots
python3 sim/test_codec.py
python3 sim/test_host.py
python3 sim/test_p1_sim.py --sweep
if command -v iverilog >/dev/null && command -v cocotb-config >/dev/null; then
  for s in 1 2 3; do
    (cd ../test && make -s COCOTB_TEST_MODULES=test_cport MODULE=test_cport N_FRAMES=400 SEED=$s 2>&1 \
       | grep -E "frames, RTL|FAIL=|Error")
  done
fi
