import numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
P = ["pad", "inp", "env", "vz", "vzl", "thh", "thl", "thr", "ecmp", "eo", "pz", "penv", "clk", "pmp"]
T0, TP = 1.5, 2.06
def load(f):
    a = np.load(f); t = a[:, 0] * 1e6; return t, {n: a[:, 2 * k + 1] for k, n in enumerate(P)}
def edge(t, x, th, after, rising=True):
    m = (t > after) & ((x > th) if rising else (x < th)); return t[m][0] if m.any() else None
def shade(ax): ax.axvspan(T0, T0 + TP, color="#999", alpha=0.13, lw=0)
# ---------------- figure A: 0.6 V pk, adaptive
t, v = load("w_tt06.npy"); s = (t > 0.9) & (t < T0 + TP + 1.15)
fig, ax = plt.subplots(6, 1, figsize=(12, 13.5), dpi=125, sharex=True, gridspec_kw=dict(height_ratios=[1.1, 1.1, 2.4, 1.3, 1.1, 1.3]))
for a in ax: shade(a); a.grid(alpha=0.25)
ax[0].plot(t[s], v["pad"][s], lw=0.5, color="#333"); ax[0].set_ylabel("rf_in (V)\nat the pin")
ax[0].set_title("1  Antenna voltage at ua[0]: 0.6 V pk carrier on 0.9 V, shortest ISO pause (shaded, 2.06 us); the tank rings down with tau = 2Q/w = 282 ns", fontsize=9, loc="left")
ax[1].plot(t[s], v["inp"][s], lw=0.5, color="#555"); ax[1].set_ylabel("inp (V)")
ax[1].set_title("2  inp: after Cin, centred on this macro's vcm by Rin (DC from the pin is blocked)", fontsize=9, loc="left")
for n, c, lw, lab in (("env", "#d8823a", 1.4, "env (peak follower)"), ("thh", "#3aa05a", 1.0, "thh = 0.6 point (release level)"), ("thl", "#2e7d32", 1.0, "thl = 0.4 point (detect level)"),
                      ("thr", "#7c3aed", 1.6, "thr (selected: thl, then thh during the pause)"), ("vz", "#333", 1.0, "vz (zero-amplitude replica)"), ("vzl", "#999", 1.0, "vzl = vz - nVt ln4")):
    ax[2].plot(t[s], v[n][s], lw=lw, color=c, label=lab, ls="--" if n in ("thh", "thl") else "-")
td = edge(t, v["penv"], 0.9, T0); tr = edge(t, v["penv"], 0.9, td + 0.1, rising=False) if td else None
ax[2].set_ylabel("V"); ax[2].legend(fontsize=7.5, loc="upper center", ncol=2)
ax[2].set_title("3  Envelope and thresholds: env decays towards vz in the pause; detection when env crosses thr (= thl), release when env climbs back above thr (= thh)", fontsize=9, loc="left")
if td:
    ax[2].annotate(f"detect  {td - T0:.2f} us after pause start", xy=(td, float(np.interp(td, t, v["env"]))), xytext=(td + 0.12, 0.475), fontsize=8, arrowprops=dict(arrowstyle="->", lw=0.8))
if tr:
    ax[2].annotate(f"release {1e3 * (tr - (T0 + TP)):.0f} ns after the pause end", xy=(tr, float(np.interp(tr, t, v["env"]))), xytext=(tr + 0.08, 0.345), fontsize=8, arrowprops=dict(arrowstyle="->", lw=0.8))
ax[3].plot(t[s], v["ecmp"][s], lw=1.1, color="#c2410c", label="ecmp (OTA output, high when env < thr)"); ax[3].plot(t[s], v["eo"][s], lw=1.1, color="#1d4ed8", label="eo (CS gain stage, inverted)")
ax[3].set_ylabel("V"); ax[3].legend(fontsize=7.5, loc="center right"); ax[3].set_title("4  Comparator and gain stage outputs (analog nodes inside the comparator chain)", fontsize=9, loc="left")
ax[4].plot(t[s], v["pz"][s], lw=1.2, color="#7c3aed", label="pz (Schmitt out: hysteresis select)"); ax[4].plot(t[s], v["penv"][s] + 0.03, lw=1.4, color="#d8823a", label="pause_env (to nfc_top)")
ax[4].set_ylabel("V"); ax[4].legend(fontsize=7.5, loc="center right"); ax[4].set_title("5  Logic outputs: pz switches thr to the release level; pause_env = 1 during the pause", fontsize=9, loc="left")
ax[5].plot(t[s], v["clk"][s] * 0.5 + 1.0, lw=0.5, color="#333", label="clk_out (u_ana), scaled"); ax[5].plot(t[s], v["pmp"][s] * 0.5, lw=1.3, color="#2563eb", label="MPD pause_out (u_ana), scaled")
ax[5].plot(t[s], v["penv"][s] * 0.5, lw=1.0, color="#d8823a", ls="--", label="pause_env, scaled"); ax[5].set_yticks([])
ax[5].legend(fontsize=7.5, loc="center right"); ax[5].set_title("6  For comparison: the v4 missing-pulse detector on the same pin flags later (when the ring-down stops the clock) and releases at once", fontsize=9, loc="left")
ax[5].set_xlabel("time (us)")
fig.suptitle("nfc_envpd waveforms, adaptive threshold (PSEL 1): tt 27 C 1.8 V, 0.6 V pk, Q = 12, schematic", fontsize=11)
plt.tight_layout(); plt.savefig("envpd_waves_06.png"); plt.close(fig)
# ---------------- figure B: 0.15 V pk (weak field, silent by design)
t, v = load("w_tt015.npy"); s = (t > 0.9) & (t < T0 + TP + 1.15)
fig, ax = plt.subplots(3, 1, figsize=(12, 7.5), dpi=125, sharex=True, gridspec_kw=dict(height_ratios=[1, 2.2, 1.2]))
for a in ax: shade(a); a.grid(alpha=0.25)
ax[0].plot(t[s], v["pad"][s], lw=0.5, color="#333"); ax[0].set_ylabel("rf_in (V)"); ax[0].set_title("1  Weak field: 0.15 V pk at the pin", fontsize=9, loc="left")
for n, c, lw, lab in (("env", "#d8823a", 1.4, "env"), ("thr", "#7c3aed", 1.6, "thr (= thl)"), ("vz", "#333", 1.0, "vz"), ("vzl", "#999", 1.0, "vzl")):
    ax[1].plot(t[s], v[n][s], lw=lw, color=c, label=lab)
ax[1].legend(fontsize=8, loc="upper right"); ax[1].set_ylabel("V")
ax[1].set_title("2  env - vz is only ~43 mV, so thl = vzl + 0.4 (env - vzl) stays below vz: env (which can only fall to vz) never crosses thr", fontsize=9, loc="left")
ax[2].plot(t[s], v["penv"][s], lw=1.4, color="#d8823a", label="pause_env (stays 0: silent, no false pause)"); ax[2].plot(t[s], v["pmp"][s] * 0.9 + 0.05, lw=1.2, color="#2563eb", label="MPD pause_out (detects the pause)")
ax[2].legend(fontsize=8, loc="center right"); ax[2].set_xlabel("time (us)"); ax[2].set_ylabel("V")
ax[2].set_title("3  Below about 0.3 V pk the envelope path is silent by design; PSEL 0 / 5 use the MPD there", fontsize=9, loc="left")
fig.suptitle("nfc_envpd at weak field: tt 27 C 1.8 V, 0.15 V pk (schematic)", fontsize=11)
plt.tight_layout(); plt.savefig("envpd_waves_015.png"); print("ok")
