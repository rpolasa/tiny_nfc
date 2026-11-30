"""
test_codec.py - frame-level test of the firmware C code (no PIO): the C tag core is driven with the
pause-end intervals that the PIO front end will deliver, its reply slots are turned into the LM
sample stream the PIO reader will capture, and the C reader codec decodes it.  Runs the same 11
checks as the cocotb RTL test for several pause lengths / interval jitters, and checks rd_pauses()
against model/iso14443a.py.

    python3 pico/sim/test_codec.py
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import nfclib  # noqa: E402
import session  # noqa: E402
from session import iso  # noqa: E402


class FrameTransport:
    """Event-level model of the P1 loopback (PIO replaced by arithmetic)."""

    def __init__(self, pause_len=34, jitter=0, rng=None, fdt_base=1172, rw_pages=2, cc3=0):
        self.P, self.jit, self.rng = pause_len, jitter, rng or random.Random(1)
        self.fdt_base, self.rw, self.cc3 = fdt_base, rw_pages, cc3
        self.tag = None

    def reset(self):
        self.tag = nfclib.Tag(session.UID_CFG, self.rw, self.cc3)

    def state(self):
        return self.tag.state

    def txrx(self, bits):
        starts, total, last_end = nfclib.rd_pauses(bits, self.P)
        ref, ref_total = iso.miller_pauses(bits, pause_len=self.P)
        assert starts == [a for a, _ in ref] and total == ref_total, "rd_pauses != iso14443a"
        ends = [s + self.P for s in starts]
        prev = -100000
        for e in ends:
            cnt = e - prev - self.P - 1                      # carrier edges counted by nfc_tag_rx
            if self.jit:
                cnt += self.rng.randint(-self.jit, self.jit)
            self.tag.interval(max(cnt, 0))
            prev = e
        n, words = self.tag.eof()
        if n == 0:
            return None, None
        slots = nfclib.slots_from_words(n, words)
        assert slots[-1] == 0
        nper = last_end + self.fdt_base + len(slots) * 8 + 256
        smp = [0] * nper
        base = last_end + self.fdt_base
        for q, v in enumerate(slots):
            if v:
                for i in range(8):
                    smp[base + 8 * q + i] = 1
        raw, fdt = nfclib.rd_decode(smp, last_end)
        if isinstance(raw, int):
            raise AssertionError(f"rd_decode error {raw}")
        assert [1] + raw == self.tag.reply_bits(), "decoded bits != tag_reply_bits"
        return raw, fdt


def main():
    ok = True
    for P, jit, rw in [(28, 0, 2), (34, 0, 2), (41, 0, 2), (28, 8, 2), (41, 8, 2), (34, 12, 2),
                       (28, 0, 12), (34, 0, 12), (41, 8, 12)]:   # rw=12: the 2x2 chip, firmware 1.1 default
        tr = FrameTransport(pause_len=P, jitter=jit, rng=random.Random(P * 100 + jit), rw_pages=rw)
        res = session.Session(tr, fdt_tol=0, log=lambda s: None, rw_pages=rw).run()
        npass = sum(1 for _, p, _ in res if p)
        print(f"pause={P:2d} jitter=+-{jit:2d} rw={rw:2d}: {npass}/{len(res)} checks pass")
        for name, p, d in res:
            if not p:
                print("   FAIL", name, d)
        ok &= npass == len(res)

    # read-only CC (Option A) and RW_PAGES=12 (Option B) memory images
    for rw, cc3 in [(0, 0x0F), (12, 0x00)]:
        tag = nfclib.Tag(session.UID_CFG, rw, cc3)
        mem = iso.default_memory(session.UID, rw_pages=rw)
        mem[15] = cc3
        got = [tag.mem(a) for a in range(64)]
        good = got == mem
        print(f"memory image rw_pages={rw:2d} cc3=0x{cc3:02X}: {'OK' if good else 'MISMATCH'}")
        ok &= good

    # robustness: random garbage between valid frames must never crash or wedge the tag
    rng = random.Random(7)
    tr = FrameTransport(pause_len=34, jitter=4, rng=rng)
    tr.reset()
    for _ in range(3000):
        nb = rng.randint(1, 120)
        tr.txrx([rng.randint(0, 1) for _ in range(nb)])
    r, fdt = tr.txrx(iso.short_frame_bits(0x52))
    good = session.deframe(r) == [0x44, 0x00]
    print(f"3000 random frames then WUPA -> ATQA: {'OK' if good else 'FAIL'}"
          f"  (tag stats sof/eof/ok/bad/ferr/reply = {[tr.tag.stat(k) for k in range(6)]})")
    ok &= good
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
