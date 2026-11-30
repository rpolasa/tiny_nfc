import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt, csv
fig, ax = plt.subplots(1, 2, figsize=(11, 3.8), dpi=130)
for f, lab, c in [("tt27", "tt 27 C (40)", "#3a6fd8"), ("ss-40", "ss -40 C 1.62 V (15)", "#d8823a"), ("ff-40", "ff -40 C 1.98 V (15)", "#3aa05a")]:
    rows = list(csv.DictReader(open(f"/home/claude/v7/analog/ana/mc/mc_envpd_{f}.csv")))
    off = [float(r["off_mV"]) for r in rows]; mar = [float(r["margin_ad_mV"]) for r in rows]
    ax[0].hist(off, bins=12, alpha=0.55, label=lab, color=c); ax[1].hist(mar, bins=12, alpha=0.55, label=lab, color=c)
ax[0].set_title("Comparator trip offset (mV)", fontsize=10); ax[1].set_title("Adaptive no-field margin m0 + offset (mV); < 0 = false pause", fontsize=10)
ax[1].axvline(0, color="r", lw=1)
for a in ax: a.legend(fontsize=8); a.set_ylabel("samples")
plt.tight_layout(); plt.savefig("mc_envpd.png"); print("ok")
