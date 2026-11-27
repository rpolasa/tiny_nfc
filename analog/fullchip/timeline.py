"""Reader schedule for one READ-ID transaction (7-byte UID, cascade level 1+2), absolute carrier cycles."""
import sys, json
sys.path.insert(0, "/home/claude/gh_tiny_nfc/model")
import iso14443a as iso
FC = 13.56e6; T = 1/FC
UID_CFG = 0xA
U = [0x00, 0x54, 0x54, 0x4E, 0x46, 0x43, 0x30 | UID_CFG]
CL1 = [0x88] + U[0:3]; CL1 += [CL1[0] ^ CL1[1] ^ CL1[2] ^ CL1[3]]
CL2 = U[3:7]; CL2 += [CL2[0] ^ CL2[1] ^ CL2[2] ^ CL2[3]]
PAUSE = 39                 # driver-off cycles (2.88 us)
T_FIELD_ON = 0             # cycle
T_RST = 3e-6               # rst_n release (s)
START = 271                # first command at ~20 us
GAP = 1200                 # PCD waits >= 1172/fc after the end of the PICC frame

def with_crc(b): return b + iso.crc_a(b)

# (name, reader bits, expected tag reply bytes, reply has CRC already in bytes?)
STEPS_ALL = [
    ("REQA",    iso.short_frame_bits(0x26),            [0x44, 0x00]),
    ("ANTICOLL CL1", iso.std_frame_bits([0x93, 0x20]), CL1),
    ("SELECT CL1",   iso.std_frame_bits(with_crc([0x93, 0x70] + CL1)), with_crc([0x04])),
    ("ANTICOLL CL2", iso.std_frame_bits([0x95, 0x20]), CL2),
    ("SELECT CL2",   iso.std_frame_bits(with_crc([0x95, 0x70] + CL2)), with_crc([0x00])),
]

import os
STEPS = STEPS_ALL[:int(os.environ.get("NSTEPS", "1"))]

def build():
    n = START; out = []
    for name, bits, reply in STEPS:
        pauses, end = iso.miller_pauses(bits, pause_len=PAUSE, start=n)
        last_end = pauses[-1][1]
        # predicted tag reply (verified later by the gate-level run): FDT from last pause end
        # last data bit: determines 1172/1236
        fdt = 1236 if bits[-1] == 1 else 1172
        rbits = iso.std_frame_bits(reply)
        r0 = last_end + fdt                    # first modulation edge (predicted)
        r_len = (1 + len(rbits)) * iso.BIT
        out.append(dict(name=name, bits=bits, pauses=pauses, frame_end=end, reply=reply,
                        reply_bits=rbits, reply_start_pred=r0, reply_end_pred=r0 + r_len))
        n = r0 + r_len + GAP
    return out

if __name__ == "__main__":
    tl = build()
    for s in tl:
        p = s["pauses"]
        print(f"{s['name']:14s} pauses {len(p):3d}  {p[0][0]*T*1e6:8.2f}-{p[-1][1]*T*1e6:8.2f} us   reply "
              f"{s['reply_start_pred']*T*1e6:8.2f}-{s['reply_end_pred']*T*1e6:8.2f} us  {' '.join('%02X'%b for b in s['reply'])}")
    print("total", tl[-1]["reply_end_pred"]*T*1e3, "ms")
    json.dump(tl, open("timeline.json", "w"))
