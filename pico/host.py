#!/usr/bin/env python3
"""
host.py - PC side of tiny_nfc stage P (Raspberry Pi Pico 2 W running tiny_nfc_pico.uf2).

    python host.py ports                      list serial ports
    python host.py p1   [--port COM5]         P1 loopback regression: the 11 checks of the cocotb test
    python host.py soak [--port COM5] -n 100  P1 repeated N times (FDT histogram, failure count)
    python host.py sweep [--port COM5]        P1 over reader pause length 28..41 and MPD timeout
    python host.py p3   [--port COM5]         P3: reader -> TT chip in emulation mode (no state readback)
    python host.py monitor [--port COM5]      P2: print every frame the tag sees (phone / PN532 log)
    python host.py cmd "cfg lm=onchip"        send one raw command
Results are written to ../results/pico_<mode>_<time>.json (and .csv for monitor).
Needs: Python 3.8+, pyserial (pip install pyserial).
"""
import argparse
import csv
import datetime as dt
import json
import re
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import session  # noqa: E402  (also puts ../model on sys.path)

try:
    import serial
    import serial.tools.list_ports
except ImportError:                       # pragma: no cover
    serial = None

RESULTS = os.path.join(HERE, "..", "results")
STATES = {0: "IDLE", 1: "READY1", 2: "READY2", 3: "ACTIVE", 4: "HALT"}


def find_port():
    for p in serial.tools.list_ports.comports():
        if (p.vid, p.pid) == (0x2E8A, 0x0009) or "Pico" in (p.description or ""):
            return p.device
    return None


class Pico:
    def __init__(self, port=None, timeout=2.0):
        if serial is None:
            sys.exit("pyserial missing: pip install pyserial")
        port = port or find_port()
        if not port:
            sys.exit("no Pico found - give --port (python host.py ports)")
        self.s = serial.Serial(port, 115200, timeout=timeout)
        time.sleep(0.2)
        self.s.reset_input_buffer()
        r = self.cmd("ping")
        if not r.startswith("pong"):
            sys.exit(f"unexpected answer to ping: {r!r}")
        self.version = r
        self.port = port

    def cmd(self, line, multi=False, end="l end"):
        self.s.write((line + "\n").encode())
        if not multi:
            return self.s.readline().decode(errors="replace").strip()
        out = []
        while True:
            ln = self.s.readline().decode(errors="replace").strip()
            if not ln or ln == end:
                return out
            out.append(ln)


class PicoTransport:
    """session.py transport over USB: P1 (tag on the Pico) or P3 (TT chip, no state readback)."""

    def __init__(self, pico, read_state=True):
        self.p, self.read_state = pico, read_state

    def reset(self):
        if self.read_state:
            r = self.p.cmd("reset")
            if r != "ok reset":
                raise session.CheckError(f"reset: {r}")

    def txrx(self, bits):
        r = self.p.cmd("t " + "".join(str(b) for b in bits))
        if r == "r none":
            return None, None
        f = r.split()
        if len(f) < 3 or f[0] != "r" or f[1] == "err":
            raise session.CheckError(f"reader: {r}")
        fdt, n = int(f[1]), int(f[2])
        raw = [int(c) for c in f[3]] if n else []
        return raw, fdt

    def state(self):
        if not self.read_state:
            return None
        r = self.p.cmd("tag")
        return int(r.split("state=")[1].split()[0])


def save(mode, data):
    os.makedirs(RESULTS, exist_ok=True)
    fn = os.path.join(RESULTS, f"pico_{mode}_{dt.datetime.now():%Y%m%d_%H%M%S}.json")
    with open(fn, "w") as f:
        json.dump(data, f, indent=1)
    print("saved", os.path.relpath(fn))


def pico_rw(pico, a):
    """RW_PAGES the checks assume: --rw if given, else the tag's current cfg (firmware 1.1 default 12)."""
    if getattr(a, "rw", None) is not None:
        return a.rw
    m = re.search(r"\brw=(\d+)", pico.cmd("cfg"))
    return int(m.group(1)) if m else 2


def run_session(pico, read_state=True, tol=2, quiet=False, rw_pages=2):
    s = session.Session(PicoTransport(pico, read_state), fdt_tol=tol,
                        log=(lambda m: None) if quiet else print, rw_pages=rw_pages)
    t0 = time.time()
    res = s.run()
    return res, s.fdts, time.time() - t0


def cmd_p1(a):
    p = Pico(a.port)
    print(p.version, "on", p.port)
    print(p.cmd("cfg reader=on"))
    rw = pico_rw(p, a)
    res, fdts, t = run_session(p, tol=a.tol, rw_pages=rw)
    npass = sum(1 for _, ok, _ in res if ok)
    print(f"P1 loopback (rw={rw}): {npass}/{len(res)} checks pass in {t:.1f} s")
    print(p.cmd("tag"))
    save("p1", dict(version=p.version, cfg=p.cmd("cfg"), results=res, fdts=fdts))
    return 0 if npass == len(res) else 1


def cmd_soak(a):
    p = Pico(a.port)
    print(p.cmd("cfg reader=on"))
    fails, hist = 0, {}
    rw = pico_rw(p, a)
    t0 = time.time()
    for i in range(a.n):
        res, fdts, _ = run_session(p, tol=a.tol, quiet=True, rw_pages=rw)
        bad = [r for r in res if not r[1]]
        fails += bool(bad)
        for _, f, e in fdts:
            if f is not None:
                hist[f - e] = hist.get(f - e, 0) + 1
        if bad:
            print(f"run {i}: FAIL {bad[0][0]} {bad[0][2]}")
        elif (i + 1) % 10 == 0:
            print(f"run {i + 1}/{a.n}: ok, {fails} failed so far")
    print(f"soak: {a.n - fails}/{a.n} sessions pass in {time.time() - t0:.0f} s; FDT error histogram {hist}")
    print(p.cmd("tag"))
    save("soak", dict(n=a.n, fails=fails, fdt_err_hist=hist, tag=p.cmd("tag")))
    return 0 if fails == 0 else 1


def cmd_sweep(a):
    p = Pico(a.port)
    rows = []
    for mpd in (4, 8, 16, 24, 31):
        for pl in (28, 34, 41):
            print(p.cmd(f"cfg mpd={mpd} pl={pl} reader=on"))
            res, fdts, _ = run_session(p, tol=a.tol, quiet=True, rw_pages=pico_rw(p, a))
            npass = sum(1 for _, ok, _ in res if ok)
            rows.append(dict(mpd=mpd, pause=pl, passed=npass, total=len(res)))
            print(f"mpd={mpd:2d} ({mpd * 13.3:5.0f} ns)  pause={pl}: {npass}/{len(res)}")
    print(p.cmd("cfg mpd=16 pl=34"))
    save("sweep", rows)
    return 0


def cmd_p3(a):
    p = Pico(a.port)
    print(p.version, "on", p.port, "- P3: reader drives the TT chip (ui[0]=1 emulation mode)")
    print(p.cmd("cfg reader=on"))
    input("Power-cycle / reset the TT chip (rst_n), then press Enter ...")
    rw = a.rw if a.rw is not None else 12            # the 2x2 chip: RW_PAGES = 12
    res, fdts, t = run_session(p, read_state=False, tol=a.tol, rw_pages=rw)
    npass = sum(1 for _, ok, _ in res if ok)
    print(f"P3 silicon (emulation mode, rw={rw}): {npass}/{len(res)} checks pass in {t:.1f} s")
    save("p3", dict(version=p.version, results=res, fdts=fdts))
    return 0 if npass == len(res) else 1


def describe(nb, bpos, raw):
    b = bytes.fromhex(raw) if raw else b""
    if nb == 0 and bpos == 7:
        c = b[0] & 0x7F
        return {0x26: "REQA", 0x52: "WUPA"}.get(c, f"short {c:02X}")
    if not b:
        return f"{nb} bytes + {bpos} bits"
    c = b[0]
    if c in (0x93, 0x95, 0x97) and len(b) > 1:
        lvl = {0x93: 1, 0x95: 2, 0x97: 3}[c]
        return f"SELECT CL{lvl}" if b[1] == 0x70 else f"ANTICOLL CL{lvl} NVB={b[1]:02X}"
    names = {0x30: "READ", 0xA2: "WRITE", 0x50: "HLTA", 0x60: "GET_VERSION", 0x3A: "FAST_READ",
             0x1B: "PWD_AUTH", 0x3C: "READ_SIG", 0x39: "READ_CNT", 0xE0: "RATS", 0xA0: "COMP_WRITE"}
    n = names.get(c, f"cmd {c:02X}")
    if c in (0x30, 0xA2) and len(b) > 1:
        n += f" page {b[1]}"
    return n


def cmd_monitor(a):
    p = Pico(a.port)
    if a.reader_off:
        print(p.cmd("cfg reader=off"))
    print(p.version, "on", p.port, "- monitoring tag frames (Ctrl-C to stop)")
    print(p.cmd("cfg"))
    os.makedirs(RESULTS, exist_ok=True)
    fn = os.path.join(RESULTS, f"pico_monitor_{dt.datetime.now():%Y%m%d_%H%M%S}.csv")
    unsupported = {}
    with open(fn, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_us", "command", "bytes", "nb", "bpos", "ok", "bad", "state", "reply", "slots", "late"])
        try:
            while True:
                for ln in p.cmd("log", multi=True):
                    q = ln.split()
                    if q[0] != "l" or len(q) < 10:
                        continue
                    t, nb, bpos, ok, bad, st, kind, ns, late = q[1:10]
                    raw = q[10] if len(q) > 10 else ""
                    d = describe(int(nb), int(bpos), raw)
                    flag = "OK " if ok == "1" else ("BAD" if bad == "1" else "   ")
                    print(f"{int(t) / 1e6:12.6f}  {flag} {d:24s} {raw:20s} -> {kind:5s} "
                          f"{STATES.get(int(st), st):7s}{'  LATE' if late == '1' else ''}")
                    w.writerow([t, d, raw, nb, bpos, ok, bad, st, kind, ns, late])
                    if bad == "1" or (ok == "0" and kind == "-"):
                        unsupported[d] = unsupported.get(d, 0) + 1
                f.flush()
                time.sleep(0.05)
        except KeyboardInterrupt:
            pass
    print("\n", p.cmd("tag"))
    if unsupported:
        print("frames without an answer:", unsupported)
    print("log saved", os.path.relpath(fn))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["ports", "p1", "soak", "sweep", "p3", "monitor", "cmd"])
    ap.add_argument("text", nargs="?", help="raw command for 'cmd'")
    ap.add_argument("--port")
    ap.add_argument("-n", type=int, default=100, help="soak: number of sessions")
    ap.add_argument("--tol", type=int, default=2, help="FDT tolerance in carrier cycles")
    ap.add_argument("--rw", type=int, help="RW_PAGES the checks assume (default: from the Pico's cfg; p3: 12)")
    ap.add_argument("--reader-off", action="store_true", help="monitor: stop the on-board reader (P2)")
    a = ap.parse_args()
    if a.mode == "ports":
        for p in serial.tools.list_ports.comports():
            print(p.device, p.description, f"{p.vid or 0:04X}:{p.pid or 0:04X}")
        return 0
    if a.mode == "cmd":
        p = Pico(a.port)
        text = a.text or "help"
        ends = {"tm": "tm end", "log": "l end"}          # multi-line answers and their last line
        if text in ends:
            for ln in p.cmd(text, multi=True, end=ends[text]):
                print(ln)
        else:
            print(p.cmd(text))
        return 0
    return {"p1": cmd_p1, "soak": cmd_soak, "sweep": cmd_sweep, "p3": cmd_p3, "monitor": cmd_monitor}[a.mode](a)


if __name__ == "__main__":
    sys.exit(main())
