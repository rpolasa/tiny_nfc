import csv, glob, numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
w = 8.5199e7; T = 73.75
rows = []
for f in glob.glob("q*_a*_ad.csv"): rows += list(csv.DictReader(open(f)))
rows += [dict(amp="0.6", Q="12", env_detect_us="0.557", env_margin_us="1.503", env_release_after_pause_end_ns="262.4", mp_detect_us="1.514", mp_margin_us="0.546", mp_release_after_pause_end_ns="38.1"),
         dict(amp="0.3", Q="12", env_detect_us="0.817", env_margin_us="1.243", env_release_after_pause_end_ns="272.1", mp_detect_us="1.291", mp_margin_us="0.769", mp_release_after_pause_end_ns="39.6")]
f = lambda v: float(v) if v not in ("nan", "", None) else np.nan
fig, ax = plt.subplots(1, 2, figsize=(13, 4.8), dpi=150)
tmax = 0.448
for a, ls, mk in (("0.6", "-", "o"), ("0.3", "--", "s")):
    rr = sorted([r for r in rows if r["amp"] == a], key=lambda r: float(r["Q"]))
    tau = np.array([2 * float(r["Q"]) / w * 1e6 for r in rr])
    em = np.array([f(r["env_margin_us"]) for r in rr]); mm = np.array([f(r["mp_margin_us"]) for r in rr])
    er = np.array([f(r["env_release_after_pause_end_ns"]) for r in rr])
    ax[0].plot(tau, em, ls, marker=mk, color="#2563eb", label=f"envelope path, {a} V pk")
    ax[0].plot(tau, np.nan_to_num(mm, nan=0.0), ls, marker=mk, color="#dc2626", label=f"MPD, {a} V pk (0 = pause missed)")
    for t, m in zip(tau, mm):
        if np.isnan(m) or m < 0.05: ax[0].plot(t, 0, "x", color="#dc2626", ms=10, mew=2)
    ax[1].plot(tau, er / T, ls, marker=mk, color="#2563eb", label=f"envelope release lag, {a} V pk")
for x in ax:
    x.axvspan(tmax, 0.75, color="#999", alpha=0.18); x.grid(alpha=0.3); x.set_xlim(0, 0.75)
    x.set_xlabel("RF envelope time constant at the pad, tau (us)   [Q = tau x w / 2;  Q 12 = 0.28 us]")
ax[0].text(tmax + 0.01, 1.62, "beyond ISO at the shortest\npause (t2 < 10/fc)", fontsize=8, color="#444", va="top")
ax[0].set_ylabel("detect margin to pause end (us)"); ax[0].set_ylim(-0.05, 1.8)
ax[0].set_title("Detection on the shortest ISO pause (2.06 us), tt 27 C 1.8 V")
ax[0].legend(fontsize=7.5, loc="lower left")
ax[1].axhline(2, color="#16a34a", lw=1.5); ax[1].text(0.16, 1.55, "FDT compensation for PSEL 1-4 = 2 periods: below this line the reply is early", fontsize=7.5, color="#166534")
ax[1].set_ylabel("release after pause end (carrier periods, 73.75 ns)"); ax[1].set_title("Envelope release lag (sets the FDT)")
ax[1].legend(fontsize=7.5, loc="lower right"); ax[1].set_ylim(0, 6.5)
plt.tight_layout(); plt.savefig("/home/claude/v7/docs/review_img/tau_sweep.png"); print("ok")
