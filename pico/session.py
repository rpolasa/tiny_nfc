"""
session.py - the 11 checks of test/test_nfc.py::full_session, independent of the transport.

Used by
  pico/sim/test_codec.py  (C port at frame level)
  pico/sim/test_p1_sim.py (PIO programs + C port, cycle level at 150 MHz)
  pico/host.py            (real Pico 2 W over USB: P1 loopback, P3 silicon in emulation mode)

A transport provides
  reset()               power-on reset of the tag (and its memory)
  txrx(bits)            send one frame (data bits incl. parity), return (raw_bits | None, fdt | None)
  state()               ISO state of the tag (0..4), or None when it cannot be observed
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, "..", "model"), os.path.join(HERE, "model")):
    if os.path.isdir(p):
        sys.path.insert(0, p)
import iso14443a as iso  # noqa: E402

UID_CFG = 0x5
UID = [0x00, 0x54, 0x54, 0x4E, 0x46, 0x43, 0x30 | UID_CFG]
CL1 = [0x88, UID[0], UID[1], UID[2], 0x88 ^ UID[0] ^ UID[1] ^ UID[2]]
CL2 = [UID[3], UID[4], UID[5], UID[6], UID[3] ^ UID[4] ^ UID[5] ^ UID[6]]


class CheckError(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise CheckError(msg)


def deframe(bits, first_bit=0, short4=False):
    """Tag response raw bits -> bytes (checks odd parity). Same as test_nfc.py."""
    if bits is None:
        return None
    if short4:
        need(len(bits) == 4, f"expected 4-bit frame, got {len(bits)} bits")
        return [sum(b << i for i, b in enumerate(bits))]
    out, pos, cur = [], first_bit, 0
    for b in bits:
        if pos == 8:
            need(b == iso.odd_parity(cur), "parity error in tag response")
            out.append(cur)
            cur, pos = 0, 0
        else:
            cur |= b << pos
            pos += 1
    need(pos == 0, f"trailing bits {pos}")
    return out


def with_crc(data):
    return data + iso.crc_a(data)


class Session:
    def __init__(self, tr, fdt_tol=2, log=print, rw_pages=2):
        self.tr, self.tol, self.log, self.rw = tr, fdt_tol, log, rw_pages
        self.fdts = []

    def txrx(self, bits, **kw):
        raw, fdt = self.tr.txrx(bits)
        lo = bits[-1] == 1
        if raw is None:
            return None, None, lo
        return deframe(raw, **kw), fdt, lo

    def fdt_ok(self, fdt, lo, what):
        exp = iso.fdt_cycles(lo)
        self.fdts.append((what, fdt, exp))
        need(fdt is not None and abs(fdt - exp) <= self.tol, f"{what}: FDT {fdt} != {exp} (+-{self.tol})")

    def state_is(self, s, what):
        st = self.tr.state()
        if st is not None:
            need(st == s, f"{what}: state {st} != {s}")

    # ------------------------------------------------------------------ the 11 checks
    def c01_reqa(self):
        r, fdt, lo = self.txrx(iso.short_frame_bits(0x26))
        need(r == [0x44, 0x00], f"ATQA {r}")
        self.fdt_ok(fdt, lo, "ATQA")
        return f"ATQA 44 00, FDT {fdt}"

    def c02_acol1(self):
        r, fdt, lo = self.txrx(iso.std_frame_bits([0x93, 0x20]))
        need(r == CL1, f"CL1 {r}")
        self.fdt_ok(fdt, lo, "CL1")
        return "CL1 " + " ".join(f"{x:02X}" for x in r) + f", FDT {fdt}"

    def c03_sel1(self):
        r, fdt, lo = self.txrx(iso.std_frame_bits(with_crc([0x93, 0x70] + CL1)))
        need(r == with_crc([0x04]), f"SAK1 {r}")
        self.fdt_ok(fdt, lo, "SAK1")
        return f"SAK 04, FDT {fdt}"

    def c04_acol2(self):
        r, fdt, lo = self.txrx(iso.std_frame_bits([0x95, 0x20]))
        need(r == CL2, f"CL2 {r}")
        self.fdt_ok(fdt, lo, "CL2")
        return "CL2 " + " ".join(f"{x:02X}" for x in r)

    def c05_sel2(self):
        r, fdt, lo = self.txrx(iso.std_frame_bits(with_crc([0x95, 0x70] + CL2)))
        need(r == with_crc([0x00]), f"SAK2 {r}")
        self.fdt_ok(fdt, lo, "SAK2")
        self.state_is(3, "after SELECT CL2")
        return f"SAK 00 -> ACTIVE, FDT {fdt}"

    def c06_read(self):
        mem = iso.default_memory(UID, rw_pages=self.rw)
        out = []
        for page in (0, 4, 14):
            r, fdt, lo = self.txrx(iso.std_frame_bits(with_crc([0x30, page])))
            exp = [mem[(page * 4 + i) % 64] for i in range(16)]
            need(r == with_crc(exp), f"READ {page}: {r} vs {exp}")
            self.fdt_ok(fdt, lo, f"READ{page}")
            out.append(f"p{page} FDT {fdt}")
        return "READ " + ", ".join(out)

    def c07_write(self):
        r, _, _ = self.txrx(iso.std_frame_bits(with_crc([0xA2, 5, 0xDE, 0xAD, 0xBE, 0xEF])), short4=True)
        need(r == [0x0A], f"WRITE ACK {r}")
        r, _, _ = self.txrx(iso.std_frame_bits(with_crc([0x30, 4])))
        need(r is not None and r[4:8] == [0xDE, 0xAD, 0xBE, 0xEF], f"readback {r}")
        return "WRITE p5 ACK, read back DE AD BE EF"

    def c08_nak(self):
        r, _, _ = self.txrx(iso.std_frame_bits(with_crc([0xA2, 0, 1, 2, 3, 4])), short4=True)
        need(r == [0x00], f"UID page NAK {r}")
        r, _, _ = self.txrx(iso.std_frame_bits(with_crc([0xA2, 2, 0, 0, 0x20, 0])), short4=True)
        need(r == [0x0A], f"lock write ACK {r}")
        r, _, _ = self.txrx(iso.std_frame_bits(with_crc([0xA2, 5, 1, 2, 3, 4])), short4=True)
        need(r == [0x00], f"locked page NAK {r}")
        # first page that is not writable: ROM (statically locked) page 4 + RW_PAGES, or page 16
        # (out of range) when all data pages 4..15 are writable (RW_PAGES = 12, the 2x2 chip)
        rom = 10 if self.rw <= 6 else (4 + self.rw if 4 + self.rw <= 15 else 16)
        r, _, _ = self.txrx(iso.std_frame_bits(with_crc([0xA2, rom, 1, 2, 3, 4])), short4=True)
        need(r == [0x00], f"{'ROM' if rom < 16 else 'out-of-range'} page {rom} NAK {r}")
        return f"NAK: UID page, locked page 5, {'ROM' if rom < 16 else 'out-of-range'} page {rom}"

    def c09_badcrc(self):
        bad = with_crc([0x30, 4])
        bad[-1] ^= 1
        r, _, _ = self.txrx(iso.std_frame_bits(bad))
        need(r is None, f"tag answered a bad-CRC frame: {r}")
        return "bad CRC -> no answer"

    def c10_halt(self):
        r, _, _ = self.txrx(iso.std_frame_bits(with_crc([0x50, 0x00])))
        need(r is None, f"HLTA answered {r}")
        self.state_is(4, "after HLTA")
        r, _, _ = self.txrx(iso.short_frame_bits(0x26))
        need(r is None, "REQA answered in HALT")
        r, _, _ = self.txrx(iso.short_frame_bits(0x52))
        need(r == [0x44, 0x00], f"WUPA {r}")
        return "HLTA, REQA ignored, WUPA -> ATQA"

    def c11_split(self):
        k = 8 + 5
        uidbits = [(CL1[i // 8] >> (i % 8)) & 1 for i in range(k)]
        frame = iso.std_frame_bits([0x93, 0x35]) + uidbits[:8] + [iso.odd_parity(CL1[0])] + uidbits[8:]
        raw, fdt = self.tr.txrx(frame)
        need(raw is not None, "no answer to NVB=0x35")
        rb = deframe(raw, first_bit=5)
        exp = [CL1[1]] + CL1[2:]
        need(rb == exp, f"split anticollision {rb} vs {exp}")
        self.fdt_ok(fdt, frame[-1] == 1, "split")
        return f"NVB=0x35 -> {[hex(x) for x in rb]}, FDT {fdt}"

    CHECKS = ["c01_reqa", "c02_acol1", "c03_sel1", "c04_acol2", "c05_sel2", "c06_read", "c07_write",
              "c08_nak", "c09_badcrc", "c10_halt", "c11_split"]

    def run(self):
        """Run all checks in order (they depend on each other, like the cocotb session)."""
        self.tr.reset()
        results = []
        for name in self.CHECKS:
            try:
                detail = getattr(self, name)()
                results.append((name, True, detail))
                self.log(f"PASS {name:10s} {detail}")
            except CheckError as e:
                results.append((name, False, str(e)))
                self.log(f"FAIL {name:10s} {e}")
        return results
