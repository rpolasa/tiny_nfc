"""ctypes binding of the portable firmware C code (nfc_tag_core.c, nfc_reader_codec.c) for host tests."""
import ctypes as C
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
PICO = os.path.dirname(HERE)
SO = os.path.join(HERE, "build", "libnfc.so")
SRCS = [os.path.join(PICO, "nfc_tag_core.c"), os.path.join(PICO, "nfc_reader_codec.c"),
        os.path.join(HERE, "shim.c")]


def build():
    os.makedirs(os.path.dirname(SO), exist_ok=True)
    if os.path.exists(SO) and all(os.path.getmtime(SO) > os.path.getmtime(s) for s in SRCS + [
            os.path.join(PICO, "nfc_tag_core.h"), os.path.join(PICO, "nfc_reader_codec.h")]):
        return
    subprocess.check_call(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC",
                           "-o", SO] + SRCS)


build()
lib = C.CDLL(SO)
lib.shim_tag_new.restype = C.c_void_p
lib.shim_tag_new.argtypes = [C.c_int, C.c_int, C.c_int]
for f in ("shim_tag_free", "shim_tag_state", "shim_tag_t_one"):
    getattr(lib, f).argtypes = [C.c_void_p]
lib.shim_tag_stat.argtypes = [C.c_void_p, C.c_int]
lib.tag_rx_interval.argtypes = [C.c_void_p, C.c_uint32]
lib.tag_rx_eof.argtypes = [C.c_void_p, C.POINTER(C.c_uint32), C.c_int]
lib.tag_reply_bits.argtypes = [C.c_void_p, C.POINTER(C.c_uint8), C.c_int]
lib.tag_mem_byte.argtypes = [C.c_void_p, C.c_uint8]
lib.tag_mem_byte.restype = C.c_uint8
lib.rd_pauses.argtypes = [C.POINTER(C.c_uint8), C.c_int, C.c_int, C.POINTER(C.c_uint16), C.c_int,
                          C.POINTER(C.c_int), C.POINTER(C.c_int)]
lib.rd_apply_pauses.argtypes = [C.POINTER(C.c_uint32), C.c_uint32, C.c_uint32, C.POINTER(C.c_uint16),
                                C.c_int, C.c_int, C.c_int]
lib.rd_decode.argtypes = [C.POINTER(C.c_uint32), C.c_int, C.c_int, C.POINTER(C.c_uint8), C.c_int,
                          C.POINTER(C.c_int)]

MAXW = 96


class Tag:
    def __init__(self, uid_cfg=5, rw_pages=2, cc3=0x00):
        self.p = lib.shim_tag_new(uid_cfg, rw_pages, cc3)

    def __del__(self):
        lib.shim_tag_free(self.p)

    def interval(self, cnt):
        return lib.tag_rx_interval(self.p, cnt & 0xFFFFFFFF)

    def eof(self):
        w = (C.c_uint32 * MAXW)()
        n = lib.tag_rx_eof(self.p, w, MAXW)
        return n, list(w)

    def reply_bits(self):
        b = (C.c_uint8 * 200)()
        n = lib.tag_reply_bits(self.p, b, 200)
        return list(b[:n])

    @property
    def state(self):
        return lib.shim_tag_state(self.p)

    @property
    def t_one(self):
        return lib.shim_tag_t_one(self.p)

    def stat(self, k):
        return lib.shim_tag_stat(self.p, k)

    def mem(self, a):
        return lib.tag_mem_byte(self.p, a)


def rd_pauses(bits, pause_len):
    b = (C.c_uint8 * max(1, len(bits)))(*bits)
    s = (C.c_uint16 * 200)()
    tot, le = C.c_int(), C.c_int()
    n = lib.rd_pauses(b, len(bits), pause_len, s, 200, C.byref(tot), C.byref(le))
    return list(s[:n]), tot.value, le.value


def rd_decode(sample_bits, last_end):
    nw = (len(sample_bits) + 31) // 32
    w = (C.c_uint32 * nw)()
    for i, v in enumerate(sample_bits):
        if v:
            w[i >> 5] |= 1 << (i & 31)
    out = (C.c_uint8 * 400)()
    fdt = C.c_int()
    n = lib.rd_decode(w, len(sample_bits), last_end, out, 400, C.byref(fdt))
    return (list(out[:n]) if n >= 0 else n), fdt.value


def slots_from_words(n, words):
    """Expand a tag_rx_eof() result into the per-slot LM list (S+1 slots)."""
    S = words[0]
    assert S + 1 == n
    return [(words[1 + q // 32] >> (q % 32)) & 1 for q in range(S + 1)]
