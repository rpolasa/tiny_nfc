"""
test_cport.py - equivalence of the Pico firmware C port (pico/nfc_tag_core.c) with the RTL (nfc_core).

A random but state-aware command stream (REQA/WUPA, anticollision with random NVB splits, SELECT with
right/wrong UID and CRC, READ/WRITE of random pages incl. locks and ROM pages, HLTA, garbage frames)
is sent to the RTL (emulation-mode clocking, bit-accurate reader model of test_nfc.py) and, at the
same time, to the C port at frame level.  Every reply (raw bits incl. SOF/parity/CRC), every FDT
class and the ISO state after every frame must match.

    make COCOTB_TEST_MODULES=test_cport MODULE=test_cport      (N_FRAMES=300 to lengthen)
"""
import os
import random
import sys

import cocotb

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pico", "sim"))
sys.path.insert(0, os.path.join(HERE, "..", "pico"))
import nfclib  # noqa: E402
from test_nfc import Reader, reset, UID, CL1, CL2, with_crc  # noqa: E402
import iso14443a as iso  # noqa: E402


def rand_frame(rng, st):
    # steer towards ACTIVE half of the time so Type 2 commands are exercised in every state
    if st in (0, 4) and rng.random() < 0.35:
        return "WUPA", iso.short_frame_bits(0x52)
    if st in (1, 2) and rng.random() < 0.5:
        sel, cl = (0x93, CL1) if st == 1 else (0x95, CL2)
        return f"SEL {sel:02X}", iso.std_frame_bits(with_crc([sel, 0x70] + cl))
    r = rng.random()
    if r < 0.08:
        return "REQA", iso.short_frame_bits(0x26)
    if r < 0.14:
        return "WUPA", iso.short_frame_bits(0x52)
    cl = CL1 if (st in (0, 1, 4) or rng.random() < 0.5) else CL2
    sel = 0x93 if cl is CL1 else 0x95
    if r < 0.30:                                            # anticollision, random split
        k = rng.randint(0, 39)
        nvb = (((16 + k) // 8) << 4) | ((16 + k) % 8)
        good = rng.random() < 0.8
        uid = [(cl[i // 8] >> (i % 8)) & 1 for i in range(k)]
        if not good and k:
            uid[rng.randrange(k)] ^= 1
        bits = iso.std_frame_bits([sel, nvb])
        for i in range(k):
            bits.append(uid[i])
            if i % 8 == 7:
                byte = sum(uid[i - 7 + j] << j for j in range(8))
                bits.append(iso.odd_parity(byte))
        return f"ACOL {sel:02X} NVB {nvb:02X}{'' if good else ' bad'}", bits
    if r < 0.42:                                            # select
        c = list(cl)
        tag = ""
        if rng.random() < 0.15:
            c[rng.randrange(5)] ^= 1 << rng.randrange(8); tag = " wrong-uid"
        f = with_crc([sel, 0x70] + c)
        if rng.random() < 0.1:
            f[-1] ^= 0x10; tag += " bad-crc"
        return f"SEL {sel:02X}{tag}", iso.std_frame_bits(f)
    if r < 0.62:
        p = rng.randint(0, 20)
        f = with_crc([0x30, p])
        if rng.random() < 0.05:
            f[-2] ^= 1
        return f"READ {p}", iso.std_frame_bits(f)
    if r < 0.80:
        p = rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 10, 15, 16])
        d = [rng.randrange(256) for _ in range(4)]
        if p == 2:
            d = [0, 0, rng.choice([0, 0x10, 0x20, 0x30]), 0]
        return f"WRITE {p}", iso.std_frame_bits(with_crc([0xA2, p] + d))
    if r < 0.86:
        return "HLTA", iso.std_frame_bits(with_crc([0x50, 0x00]))
    if r < 0.92:
        c = rng.choice([0x60, 0x1B, 0x3A, 0x00])            # unsupported commands
        return f"CMD {c:02X}", iso.std_frame_bits(with_crc([c, rng.randrange(256)]))
    n = rng.randint(1, 40)
    return "garbage", [rng.randint(0, 1) for _ in range(n)]


@cocotb.test()
async def test_cport_equivalence(dut):
    rng = random.Random(int(os.environ.get("SEED", "2026")))
    nfr = int(os.environ.get("N_FRAMES", "160"))
    rd = Reader(dut, mode="EMU", pause_len=34)
    await reset(dut, rd)
    ctag = nfclib.Tag(UID[6] & 0xF, int(os.environ.get("RW_PAGES", "2")), 0x00)
    st = 0
    stats = {}
    for i in range(nfr):
        name, bits = rand_frame(rng, st)
        # ---- C port, frame level (same intervals as the PIO front end delivers)
        starts, _, _ = nfclib.rd_pauses(bits, 34)
        prev = -100000
        for s in starts:
            ctag.interval(s + 34 - prev - 34 - 1)
            prev = s + 34
        n, _ = ctag.eof()
        c_bits = ctag.reply_bits() if n else None
        c_one = ctag.t_one
        # ---- RTL
        end = await rd.send(bits)
        raw, fdt = await rd.receive(end)
        r_bits = ([1] + raw) if raw is not None else None
        st = int(dut.state.value)
        assert r_bits == c_bits, f"frame {i} {name}: RTL {r_bits} != C {c_bits}"
        assert st == ctag.state, f"frame {i} {name}: RTL state {st} != C {ctag.state}"
        if r_bits is not None:
            exp = iso.fdt_cycles(bool(c_one))
            assert abs(fdt - exp) <= 2, f"frame {i} {name}: RTL FDT {fdt}, C class {exp}"
        key = name.split()[0]
        stats[key] = stats.get(key, 0) + 1
    dut._log.info(f"{nfr} frames, RTL == C port (replies, FDT class, state). Mix: {stats}")
