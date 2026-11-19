"""
link_budget.py - NFC (13.56 MHz, ISO 14443A) inductive link model for the TT tag.

Equivalent-circuit model (phasor, linear small-signal + hard clamp):
  Reader : circular loop r1, N1 turns, current I1 (rms)  -> H(d) on axis
  Tag    : planar coil L2 (Mohan), R2 series loss, tuned by C2, loaded-Q set by
           a parallel damping resistor Rp.  Two load-modulation (LM) options:
             A) on-chip switch on ua[1] (TT pad path ~500 ohm + 4x einvp_8 ~75 ohm)
                across the bottom capacitor of a capacitive tap (C_a top / C_b bottom)
             B) external NMOS (Ron ~ 2 ohm) driven by uo[0], switching R_mod across the tank
  Uplink : sideband current dI2 -> modulated moment dm = N2*A2*dI2/pi (square OOK, one sideband)
           -> reader sideband voltage V_sb = w*mu0*h(d)*dm  (reciprocity, coaxial loops)
  Downlink: tap amplitude vs AFE sensitivity (from ngspice corners)
  Reference: passive ID-1 card model, used to calibrate the reader sensitivity so that
             each reader profile reads the reference card at its typical published range.

Run:  python3 link_budget.py   -> prints a table, writes link_budget.json / link_budget.png
All assumptions are listed in ASSUMPTIONS and in docs/spec.md.
"""
import json, math
import numpy as np

MU0 = 4e-7 * math.pi
FC = 13.56e6
W = 2 * math.pi * FC

ASSUMPTIONS = {
    "reader_profiles": {   # name: (equiv. radius m, N*I A-turns rms, typical ID-1 card range m)
        "phone":            (0.015, None, 0.030),
        "desktop_PN532":    (0.025, None, 0.050),
        "long_range_1W":    (0.056, None, 0.110),
    },
    "card_activation_H": 1.5,     # A/m rms, ISO 14443 Hmin, used to solve N*I per profile
    "afe_sensitivity_pk": 0.020,  # V peak at ua[0], worst PVT corner (ngspice, see analog/)
    "tap_clamp_pk": 0.6,          # V peak, external Schottky clamp on ua[0] tap node
    "tank_clamp_pk": 6.0,         # V peak, external bidirectional clamp across the tank
    "Q_loaded": 10,               # set by Rp; <=12 keeps pause detection inside 2.06 us
    "R_onchip_LM": 575.0,         # ohm, TT analog path (<500) + 4x einvp_8
    "R_on_ext": 2.0,              # ohm, external NMOS (e.g. 2N7002-class at Vgs 1.8 V: use logic-level part)
}

# ---------------------------------------------------------------- geometry helpers
def mohan_L(n, dout, din, k1=2.34, k2=2.75):
    davg = 0.5 * (dout + din); rho = (dout - din) / (dout + din)
    return k1 * MU0 * n * n * davg / (1 + k2 * rho)

def h_axis(NI, r, d):
    return NI * r * r / (2 * (r * r + d * d) ** 1.5)

# ---------------------------------------------------------------- tag model
class Tag:
    def __init__(self, name, n, a, b, trace=0.5e-3, gap=0.5e-3, R_load=None, Q=10, lm="ext",
                 R_mod_ext=150.0, tap=0.10):
        self.name, self.n = name, n
        dout = math.sqrt(a * b)                       # square-equivalent outer side
        din = dout - 2 * n * (trace + gap)
        self.L = mohan_L(n, dout, din)
        self.A = a * b * 0.85                         # mean turn area (approx.)
        length = 4 * n * 0.5 * (dout + din)
        self.R2 = 1.3 * 1.7e-8 * length / (trace * 35e-6)   # ac ~1.3x dc, 1 oz copper
        self.C = 1 / (W * W * self.L)
        self.Q = Q
        self.Rp = Q * W * self.L                      # parallel damping -> loaded Q
        self.R_load = R_load                          # passive chip load (reference card)
        self.lm, self.R_mod_ext, self.tap = lm, R_mod_ext, tap

    def zload(self, mod):
        """Load across the coil terminals (parallel network), phasor."""
        y = 1j * W * self.C + 1 / self.Rp
        if self.R_load: y += 1 / self.R_load
        if mod and self.lm == "ext":
            y += 1 / (self.R_mod_ext + ASSUMPTIONS["R_on_ext"])
        if mod and self.lm == "onchip":
            # capacitive tap: C_a (top) in series with C_b (bottom), C_a*C_b/(C_a+C_b) = C
            Ca = self.C / self.tap; Cb = self.C / (1 - self.tap)
            zb = 1 / (1j * W * Cb + 1 / ASSUMPTIONS["R_onchip_LM"])
            y = y - 1j * W * self.C + 1 / (1 / (1j * W * Ca) + zb)
        return 1 / y

    def coil_current(self, H, mod):
        voc = W * MU0 * H * self.n * self.A                 # rms, uniform-field approx.
        i = voc / (self.R2 + 1j * W * self.L + self.zload(mod))
        vt = abs(i * self.zload(mod)) * math.sqrt(2)        # tank peak
        clamp = ASSUMPTIONS["tank_clamp_pk"]
        if vt > clamp:                                       # clamp limits tank -> scale current
            i *= clamp / vt; vt = clamp
        return i, vt

    def dm(self, H):
        i0, v0 = self.coil_current(H, False)
        i1, _ = self.coil_current(H, True)
        return self.n * self.A * abs(i1 - i0) / math.pi, v0

def reader_vsb(NI, r1, d, dm):
    # reciprocity: V = w*mu0*(H/I1 per turn)*m ; H per unit current -> h_axis(N1,..)/I1
    # expressed with N*I: V_sb = w*mu0*h_axis(NI,r1,d)/I1 * dm ; we report V_sb * I1 (normalised)
    return W * MU0 * h_axis(NI, r1, d) * dm

def solve():
    out = {"assumptions": ASSUMPTIONS, "tags": {}, "ranges": {}}
    # reference passive ID-1 card (Ultralight class): 4 turns 75x46 mm, chip load ~2 kohm at threshold,
    # resistive LM with ~400 ohm
    ref = Tag("ref_ID1_card", 4, 0.075, 0.046, Q=30, R_load=2000.0, lm="ext", R_mod_ext=400.0)
    tags = [
        Tag("TT_40x40_ext_LM", 4, 0.040, 0.040, lm="ext", R_mod_ext=150.0),
        Tag("TT_40x40_onchip_LM", 4, 0.040, 0.040, lm="onchip", tap=0.10),
        Tag("TT_75x46_ext_LM", 4, 0.075, 0.046, lm="ext", R_mod_ext=150.0),
        Tag("TT_75x46_onchip_LM", 4, 0.075, 0.046, lm="onchip", tap=0.10),
    ]
    Hs = np.logspace(-2, math.log10(7.5), 120)
    for t in [ref] + tags:
        dms = [t.dm(H)[0] for H in Hs]
        vts = [t.dm(H)[1] for H in Hs]
        # downlink: tap amplitude >= sensitivity
        vtap = [min(v * t.tap, ASSUMPTIONS["tap_clamp_pk"]) for v in vts]
        hmin_dl = next((H for H, v in zip(Hs, vtap) if v >= ASSUMPTIONS["afe_sensitivity_pk"]), None)
        tau = 2 * t.Q / W
        out["tags"][t.name] = {
            "L_uH": t.L * 1e6, "C_pF": t.C * 1e12, "Rp_ohm": t.Rp, "R2_ohm": t.R2, "Q": t.Q,
            "ringdown_tau_us": tau * 1e6, "Hmin_downlink": hmin_dl,
            "dm_at_1p5": t.dm(1.5)[0], "Vtank_pk_at_1p5": t.dm(1.5)[1],
            "curve": {"H": list(Hs), "dm": dms},
        }
    # calibrate each reader profile: N*I from card activation range, Vrx_min from ref card dm there
    for rname, (r1, _, dref) in ASSUMPTIONS["reader_profiles"].items():
        NI = ASSUMPTIONS["card_activation_H"] * 2 * (r1 * r1 + dref * dref) ** 1.5 / (r1 * r1)
        vmin = reader_vsb(NI, r1, dref, ref.dm(ASSUMPTIONS["card_activation_H"])[0])
        out["ranges"][rname] = {"NI": NI, "Vsb_ref_min_rel": vmin}
        for t in tags:
            dmax = 0.0
            for d in np.linspace(0.005, 0.30, 600):
                H = h_axis(NI, r1, d)
                hdl = out["tags"][t.name]["Hmin_downlink"] or 99
                if H < hdl: break
                if reader_vsb(NI, r1, d, t.dm(H)[0]) >= vmin:
                    dmax = d
            out["ranges"][rname][t.name] = dmax
    return out, Hs, tags, ref

if __name__ == "__main__":
    out, Hs, tags, ref = solve()
    print(f"{'tag':22s} {'L uH':>6s} {'C pF':>6s} {'Rp':>6s} {'tau us':>7s} {'Hmin_dl':>8s} {'dm@1.5A/m':>10s}")
    for k, v in out["tags"].items():
        print(f"{k:22s} {v['L_uH']:6.2f} {v['C_pF']:6.1f} {v['Rp_ohm']:6.0f} {v['ringdown_tau_us']:7.3f} "
              f"{(v['Hmin_downlink'] or float('nan')):8.3f} {v['dm_at_1p5']:10.3e}")
    print("\nEstimated read range (m), uplink calibrated to an ID-1 passive card on the same reader:")
    for r, v in out["ranges"].items():
        print(f"  {r:15s} NI={v['NI']:.2f} A-t  " + "  ".join(f"{t.name}={v[t.name]*100:.1f}cm" for t in tags))
    for v in out["tags"].values():
        v.pop("curve")
    json.dump(out, open("link_budget.json", "w"), indent=1, default=float)
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for t in [ref] + tags:
            ax.loglog(Hs, [t.dm(H)[0] for H in Hs], label=t.name)
        ax.set_xlabel("Field strength H (A/m rms)"); ax.set_ylabel("Modulated moment |dm| (A·m²)")
        ax.grid(True, which="both", alpha=.3); ax.legend(fontsize=8); fig.tight_layout()
        fig.savefig("link_budget.png", dpi=130)
    except Exception as e:
        print("plot skipped:", e)
