"""
test_p1_sim.py - stage P1 loopback simulated at clk_sys = 150 MHz, cycle by cycle.

  reader SM (PIO1, nfc_reader.pio) --GP10 jumper GP2--> tag RX SM (PIO0, nfc_tag_rx)
  tag TX SM (PIO0, nfc_tag_tx) --GP4 jumper GP13--> reader SM LM sense

The PIO machine code is the pioasm output of the real .pio files; the CPUs are modelled as the
firmware does it: core1 polls the tag RX FIFO, runs the C tag core (ctypes), declares EOF after
EOF_US without a pause and feeds the reply into the TX FIFO after a processing latency; core0 clears
pause bits in the reader TX stream and decodes the RX stream with the C reader codec.

    python3 pico/sim/test_p1_sim.py              # 11 checks, default settings
    python3 pico/sim/test_p1_sim.py --sweep      # + pause length / MPD / CPU latency corners
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PICO = os.path.dirname(HERE)
sys.path.insert(0, PICO)
sys.path.insert(0, HERE)
import nfclib  # noqa: E402
import session  # noqa: E402
from pio_sim import GPIO, PIO, load_pioasm_header, MASK32  # noqa: E402

PIOASM = os.environ.get("PIOASM", "/home/claude/ext/pioasm_build/pioasm")
CLK_MHZ = 150.0
# must match main.c
N_FDT_DEFAULT = 1170          # nfc_tag_rx: FDT point = N+1 edges after the pause end -> FDT 1172/fc
EOF_US = 25
GUARD_US = 78                 # reply dropped if it would be queued later than this after the pause end


def headers():
    out = {}
    os.makedirs(os.path.join(HERE, "build"), exist_ok=True)
    for f in ("nfc_tag.pio", "nfc_reader.pio"):
        h = os.path.join(HERE, "build", f + ".h")
        src = os.path.join(PICO, f)
        if not os.path.exists(h) or os.path.getmtime(h) < os.path.getmtime(src):
            subprocess.check_call([PIOASM, src, h])
        out.update(load_pioasm_header(h))
    return out


class P1:
    def __init__(self, n_fdt=N_FDT_DEFAULT, mpd=16, pause_len=34, cpu_latency_us=10.0, lm_pin=4,
                 poll=24, rw_pages=2, cc3=0):
        self.cfg = dict(n_fdt=n_fdt, mpd=mpd, P=pause_len, lat=cpu_latency_us, poll=poll)
        self.rw, self.cc3 = rw_pages, cc3
        p = headers()
        self.g = GPIO(links={2: 10, 13: lm_pin})
        self.pio0, self.pio1 = PIO(self.g), PIO(self.g)
        # ---- tag (PIO0): rx at 0, tx after it
        rxp, txp = p["nfc_tag_rx"], p["nfc_tag_tx"]
        self.rx = self.pio0.add_sm(rxp, 0)
        self.tx = self.pio0.add_sm(txp, len(rxp["code"]))
        for lab in ("cycle", "hi_arm"):
            self.pio0.imem[rxp["labels"][lab]] = 0xE040 | (mpd & 0x1F)       # set y, mpd
        self.rx.in_base = self.rx.jmp_pin = 2
        self.rx.set_base, self.rx.set_count = 3, 1
        self.rx.osr = self.rx.x = n_fdt
        self.rx.osr_cnt = 0
        self.tx.in_base = 2
        self.tx.out_base = self.tx.set_base = lm_pin
        self.tx.join_tx()
        self.tx.x = 0
        self.tx_idle_pc = self.tx.pc
        # ---- reader (PIO1)
        self.rd = self.pio1.add_sm(p["nfc_reader"], 0)
        self.rd.set_base, self.rd.set_count = 10, 3
        self.rd.in_base = 13
        self.rd.autopull = self.rd.autopush = True
        self.k_tx = 0
        self.ovr = {}                                   # TX ring words that are not all-ones
        self.rx_words = []
        # ---- CPU state
        self.clk = 0
        self.tag = None
        self.frame_open = False
        self.t_last = 0.0
        self.pending, self.ready_at = [], 0.0
        self.late = 0
        self.armed = False
        for sm in (self.rx, self.tx, self.rd):
            sm.enabled = True

    # ------------------------------------------------------------------ transport API
    def reset(self):
        self.tag = nfclib.Tag(session.UID_CFG, self.rw, self.cc3)
        self.run_us(30)

    def state(self):
        return self.tag.state

    def now_us(self):
        return self.clk / CLK_MHZ

    def tx_abort(self):
        self.pending = []
        self.tx.txf.clear()
        if self.tx.pc != self.tx_idle_pc:               # restart the TX SM (firmware: pio_sm_restart)
            self.tx.pc, self.tx.delay, self.tx.x = self.tx_idle_pc, 0, 0
            self.tx.osr_cnt = 32
            self.g.write(self.tx.out_base, 0)

    def cpu_tag(self):
        now = self.now_us()
        while self.rx.rxf:
            x = self.rx.rxf.pop(0)
            cnt = (self.cfg["n_fdt"] - x) & MASK32
            if self.tag.interval(cnt):
                self.tx_abort()
            self.frame_open = True
            self.t_last = now
        if self.frame_open and now - self.t_last > EOF_US:
            self.frame_open = False
            n, words = self.tag.eof()
            if n:
                self.pending = words[:1 + (n + 31) // 32]
                self.ready_at = now + self.cfg["lat"]
        if self.pending and now >= self.ready_at:
            if not self.armed and now - self.t_last > GUARD_US:
                self.late += 1
                self.pending = []
            else:
                self.armed = True
                while self.pending and len(self.tx.txf) < self.tx.tx_depth:
                    self.tx.txf.append(self.pending.pop(0))
        if not self.pending:
            self.armed = False

    def step(self):
        rd = self.rd
        while len(rd.txf) < rd.tx_depth:                 # endless TX DMA
            rd.txf.append(self.ovr.get(self.k_tx, MASK32))
            self.k_tx += 1
        self.pio0.step()
        self.pio1.step()
        self.g.tick()
        self.pio0.commit()
        self.pio1.commit()
        if rd.rxf:                                       # endless RX DMA
            self.rx_words.extend(rd.rxf)
            rd.rxf.clear()
        self.clk += 1
        if self.clk % self.cfg["poll"] == 0:
            self.cpu_tag()

    def run_us(self, us):
        end = self.clk + int(us * CLK_MHZ)
        while self.clk < end:
            self.step()

    def txrx(self, bits):
        P = self.cfg["P"]
        starts, total, last_end = nfclib.rd_pauses(bits, P)
        s_word = self.k_tx + 8                           # beyond what the DMA has already fetched
        base = s_word * 32
        for st in starts:
            for k in range(P):
                q = base + st + k
                self.ovr[q >> 5] = self.ovr.get(q >> 5, MASK32) & ~(1 << (q & 31))
        nper = total + 1236 + 165 * 128 + 512
        nw = (nper + 31) // 32
        while len(self.rx_words) < s_word + nw:
            self.step()
        for k in list(self.ovr):
            if k < s_word + nw:
                del self.ovr[k]
        smp = []
        for w in self.rx_words[s_word:s_word + nw]:
            smp += [(w >> i) & 1 for i in range(32)]
        raw, fdt = nfclib.rd_decode(smp, last_end)
        self.run_us(50)                                  # gap between commands
        if isinstance(raw, int):
            if raw == -1:
                return None, None
            raise session.CheckError(f"reader decode error {raw}")
        return raw, fdt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--n-fdt", type=int, default=N_FDT_DEFAULT)
    a = ap.parse_args()
    ok = True
    corners = [dict()]
    if a.sweep:
        corners += [dict(pause_len=28), dict(pause_len=41), dict(mpd=6), dict(mpd=31),
                    dict(cpu_latency_us=45.0), dict(lm_pin=5, pause_len=30), dict(rw_pages=12)]
    for c in corners:
        t0 = time.time()
        kw = dict(n_fdt=a.n_fdt)
        kw.update(c)
        sysm = P1(**kw)
        s = session.Session(sysm, fdt_tol=1, log=lambda m: None, rw_pages=kw.get("rw_pages", 2))
        res = s.run()
        npass = sum(1 for _, p, _ in res if p)
        fdts = sorted({(e, f) for _, f, e in s.fdts})
        print(f"{str(c or 'default'):32s} {npass}/{len(res)} pass  FDT(exp,meas)={fdts}  "
              f"late={sysm.late}  sim {sysm.clk / 150e6 * 1e3:.1f} ms in {time.time() - t0:.0f} s")
        for name, p, d in res:
            if not p:
                print("    FAIL", name, d)
        ok &= npass == len(res)
    # negative checks: the tests must notice a late CPU and a broken pause detector, and a dropped
    # reply must not leak into the next frame
    s = P1(cpu_latency_us=75.0)
    s.reset()
    r1 = s.txrx(session.iso.short_frame_bits(0x26))
    s.cfg["lat"] = 10.0
    r2 = s.txrx(session.iso.short_frame_bits(0x52))
    good = r1 == (None, None) and s.late == 1 and session.deframe(r2[0]) == [0x44, 0x00] and r2[1] == 1236
    print(f"late CPU (75 us): reply dropped, next frame clean (WUPA FDT {r2[1]}): {'OK' if good else 'FAIL'}")
    ok &= good
    s = P1(mpd=1)
    s.reset()
    r = s.txrx(session.iso.short_frame_bits(0x26))
    good = r == (None, None) and s.tag.stat(4) > 100
    print(f"MPD timeout 1 poll (too short): no answer, {s.tag.stat(4)} framing errors: {'OK' if good else 'FAIL'}")
    ok &= good
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
