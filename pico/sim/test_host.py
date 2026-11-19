"""
test_host.py - runs pico/host.py (p1, soak, monitor parsing) against a fake serial port that speaks the
firmware's USB protocol (formats copied from main.c) on top of the frame-level C model.

    python3 pico/sim/test_host.py
"""
import io
import os
import sys
import types
import contextlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import nfclib  # noqa: E402
from test_codec import FrameTransport  # noqa: E402

KINDS = ["ATQA", "ACOL", "SAK", "READ", "ACK", "NAK", "-"]


class FakePico:
    """Byte-level stand-in for serial.Serial connected to tiny_nfc_pico."""

    def __init__(self, *a, **k):
        self.tr = FrameTransport(pause_len=34)
        self.tr.reset()
        self.out = io.BytesIO()
        self.buf = b""
        self.log = []

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.buf += data
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            self._handle(line.decode().strip())

    def _emit(self, s):
        pos = self.out.tell()
        self.out.seek(0, 2)
        self.out.write((s + "\n").encode())
        self.out.seek(pos)

    def readline(self):
        return self.out.readline()

    def _handle(self, line):
        cmd, _, arg = line.partition(" ")
        t = self.tr.tag
        if cmd == "ping":
            self._emit("pong tiny_nfc_pico 1.0")
        elif cmd == "reset":
            self.tr.reset()
            self._emit("ok reset")
        elif cmd == "cfg":
            self._emit("cfg mpd=16 fdt=0 lm=ext uid=5 rw=2 cc=rw pl=34 reader=on nfdt=1170 clk=150000000")
        elif cmd == "tag":
            self._emit(f"tag state={t.state} sof={t.stat(0)} eof={t.stat(1)} ok={t.stat(2)} bad={t.stat(3)} "
                       f"ferr={t.stat(4)} reply={t.stat(5)} late=0 abort=0")
        elif cmd == "t":
            bits = [int(c) for c in arg if c in "01"]
            ok0, bad0 = t.stat(2), t.stat(3)
            raw, fdt = self.tr.txrx(bits)
            self.log.append(f"l 1234 {min(len(bits) // 9, 9)} {len(bits) % 9 if len(bits) < 9 else 0} "
                            f"{int(t.stat(2) != ok0)} {int(t.stat(3) != bad0)} {t.state} "
                            f"{'-' if raw is None else 'X'} 0 0 26")
            if raw is None:
                self._emit("r none")
            else:
                self._emit(f"r {fdt} {len(raw)} " + "".join(map(str, raw)))
        elif cmd == "log":
            for l in self.log:
                self._emit(l)
            self.log = []
            self._emit("l end")
        else:
            self._emit(f"err unknown command {cmd}")


def main():
    fake_serial = types.SimpleNamespace(Serial=FakePico, tools=types.SimpleNamespace(
        list_ports=types.SimpleNamespace(comports=lambda: [])))
    import host
    host.serial = fake_serial
    host.RESULTS = os.path.join(HERE, "build", "results")
    ok = True
    for argv in (["p1", "--port", "FAKE"], ["soak", "--port", "FAKE", "-n", "3"]):
        sys.argv = ["host.py"] + argv
        f = io.StringIO()
        with contextlib.redirect_stdout(f):
            rc = host.main()
        txt = f.getvalue()
        print(f"host.py {' '.join(argv)} -> rc={rc}")
        print("   " + "\n   ".join(l for l in txt.splitlines() if "checks pass" in l or "soak:" in l or "FAIL" in l))
        ok &= rc == 0
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
