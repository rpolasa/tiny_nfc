"""Reader-side receiver: I/Q demodulation of the reader coil current, subcarrier detection per half-bit,
Manchester decode -> bytes. Works only on the SPICE waveform (independent of the gate-level LM log)."""
import numpy as np
from rawread import read_raw
import decode as dec
FC = 13.56e6; T = 1/FC; W = 2*np.pi*FC

def iq_per_cycle(t, x, t0):
    """average I/Q over each carrier cycle (absolute phase)"""
    n0 = int(np.ceil(t[0]/T)); n1 = int(np.floor(t[-1]/T)) - 1
    tu = np.arange(n0*32, n1*32) * (T/32)
    xu = np.interp(tu, t, x)
    I = (xu*np.cos(W*tu)).reshape(-1, 32).mean(1)*2
    Q = (xu*np.sin(W*tu)).reshape(-1, 32).mean(1)*2
    tc = np.arange(n0, n1)*T
    return tc, I + 1j*Q

def demod(tc, z):
    a = np.abs(z)
    # modulation signal: projection of z on the principal axis of its variation
    zc = z - z.mean(); c = np.cov(np.vstack([zc.real, zc.imag]))
    w, v = np.linalg.eigh(c); ax = v[:, -1]; m = zc.real*ax[0] + zc.imag*ax[1]
    return a, m

def decode_reply(tc, m, t_from):
    n = len(m); k = np.arange(n); ph = np.exp(-2j*np.pi*k/16)
    e = np.abs(np.convolve(m*ph, np.ones(16), "same"))           # subcarrier energy (16-cycle window)
    thr = 0.5*(np.percentile(e, 99) + np.percentile(e, 5))
    i0 = int(np.argmax((e > thr) & (tc > t_from)))
    def halves(s, nh=400):
        out = []
        for h in range(nh):
            a = s + h*64; b = a + 64
            if b > n: break
            out.append(np.abs(np.sum(m[a:b]*ph[a:b]))/64)
        return np.array(out)
    # bit timing recovery: the start offset that maximises the Manchester contrast |H(2k) - H(2k+1)|
    best, bs = -1, i0
    for s in range(max(i0 - 40, 0), i0 + 40):
        H = halves(s); nb = len(H)//2
        sc = np.sum(np.abs(H[0:2*nb:2] - H[1:2*nb:2]))
        if sc > best: best, bs = sc, s
    H = halves(bs)
    hthr = 0.5*(np.percentile(H, 95) + np.percentile(H, 5))
    hb = list(H > hthr)
    bits = dec.frames_from_halves(hb)
    by, perr = dec.bits_to_bytes(bits[1:]) if bits and bits[0] == 1 else ([], -1)
    return dict(t_sof=tc[bs], bytes=by, parity_errors=perr, half_energy=H, thr=hthr, energy=e)
