"""Final figures for the full-chip READ-ID transaction."""
import json, glob, sys, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from plots import *
import orch, decode as dec, rdemod
from edges import edges
T = orch.T; TL = orch.TL

def covered():
    out = []
    for jd in sorted(glob.glob("ch/*")):
        j = json.load(open(f"{jd}/job.json"))
        if glob.glob(f"{jd}/out.raw"): out.append(tuple(j["nom"]))
    return sorted(out)

def overview(V, rx, fn="fig1_overview.png"):
    E = all_env(); tend = 4.45e-3
    fig, ax = plt.subplots(6, 1, figsize=(13, 8.5), sharex=True,
                           gridspec_kw=dict(height_ratios=[0.6, 1.3, 1.3, 0.6, 0.6, 1.0]))
    ms = lambda t: np.asarray(t)*1e3
    # reader TX
    for a, b in orch.PAUSES: ax[0].axvspan(a*1e3, b*1e3, color=C["rd"], lw=0)
    ax[0].set_yticks([]); ax[0].set_ylabel("reader\npauses", rotation=0, ha="right", va="center")
    # tank / pin envelope (SPICE windows) + steady value elsewhere
    cov = covered()
    for a, b in cov:
        for k in (1, 2): ax[k].axvspan(a*1e3, b*1e3, color="#e8f0fe", lw=0, zorder=0)
    gapx = []; t = 0
    for a, b in cov:
        if a > t: gapx.append((t, a))
        t = b
    gapx.append((t, tend))
    st_tank, st_pin = np.median(E["tank"]), np.median(E["pin"])
    br = np.r_[0, np.where(np.diff(E["tc"]) > 2*T)[0] + 1, len(E["tc"])]
    for i0, i1 in zip(br[:-1], br[1:]):
        ax[1].plot(ms(E["tc"][i0:i1]), E["tank"][i0:i1], color=C["tank"], lw=0.3)
        ax[2].plot(ms(E["tc"][i0:i1]), E["pin"][i0:i1]*1e3, color=C["pin"], lw=0.3)
    for a, b in gapx:
        ax[1].plot([a*1e3, b*1e3], [st_tank]*2, color=C["tank"], ls=":", lw=1)
        ax[2].plot([a*1e3, b*1e3], [st_pin*1e3]*2, color=C["pin"], ls=":", lw=1)
    ax[1].set_ylabel("tank peak (V)"); ax[2].set_ylabel("ua[0] pin\npeak (mV)")
    ax[1].set_ylim(0, 7); ax[2].set_ylim(0, 560)
    # digital
    def step(a, name, lab, scale=1):
        tt, vv = V[name]; a.step(ms(np.r_[tt, tend]), np.r_[vv, vv[-1]]*scale, where="post", color=C["dig"])
        a.set_ylabel(lab, rotation=0, ha="right", va="center")
    tt, vv = V["afe_pause_r"]; ax[3].step(ms(np.r_[tt, tend]), np.r_[vv, vv[-1]], where="post", color=C["lm"])
    ax[3].set_ylabel("pause_out", rotation=0, ha="right", va="center"); ax[3].set_yticks([])
    tt, vv = V["lm"]; ax[4].step(ms(np.r_[tt, tend]), np.r_[vv, vv[-1]], where="post", color=C["lm"])
    ax[4].set_ylabel("LM (uo[0])", rotation=0, ha="right", va="center"); ax[4].set_yticks([])
    tt, vv = V["uo_out"]; st = (vv >> 5) & 7
    keep = np.r_[True, st[1:] != st[:-1]]
    ax[5].step(ms(np.r_[tt[keep], tend]), np.r_[st[keep], st[keep][-1]], where="post", color="k", lw=1.2)
    ax[5].set_yticks([0, 1, 2, 3]); ax[5].set_yticklabels(["IDLE", "READY1", "READY2", "ACTIVE"])
    ax[5].set_xlabel("time (ms)"); ax[5].set_ylim(-0.4, 3.6)
    # annotations
    for k, s in enumerate(TL):
        a = s["pauses"][0][0]*T; b = s["pauses"][-1][1]*T
        ax[0].annotate(s["name"], ((a+b)/2*1e3, 1.05), xycoords=("data", "axes fraction"), ha="center", va="bottom", fontsize=7, color=C["rd"])
        r = rx[k]
        ax[4].annotate("reader got " + " ".join("%02X" % x for x in r["bytes"]), (r["t_sof"]*1e3, 1.04),
                       xycoords=("data", "axes fraction"), ha="left", va="bottom", fontsize=7, color=C["lm"])
    ax[0].set_title("tiny_nfc full chip — one READ-ID transaction (REQA … SELECT CL2), transistor-level AFE (nfc_afe_ana) + gate-level core, "
                    "1.5 A/m, tt/27 °C/1.8 V.  Shaded = transistor-level SPICE; dotted = steady carrier between frames",
                    loc="left", pad=16)
    fig.tight_layout(); fig.savefig(fn); plt.close(fig)

def fig_pause(V, k_frame=0, k_pause=0, fn="fig2_pause_detect.png"):
    ta, tb = [x*T for x in TL[k_frame]["pauses"][k_pause]]
    t0, t1 = ta - 0.5e-6, tb + 0.9e-6
    w = load_win(t0, t1); x = (w["t"] - ta)*1e6
    fig, ax = plt.subplots(7, 1, figsize=(11, 11), sharex=True, gridspec_kw=dict(height_ratios=[1,1,1.1,1,1,1,2.6]))
    ax[0].plot(x, w["v(env)"]*0 + w["i(vsense)"]*1e3, color=C["rd"]); ax[0].set_ylabel("reader coil\nI (mA)")
    ax[0].axvspan(0, (tb-ta)*1e6, color="#e8f0fe", lw=0, zorder=0); ax[0].text(0.05, 150, "reader driver off (39/fc)", fontsize=7)
    ax[1].plot(x, w["v(tank)"], color=C["tank"]); ax[1].set_ylabel("tag tank (V)")
    ax[2].plot(x, w["v(pin)"], color=C["pin"], label="ua[0] pin (after 500 Ω/5 pF pad path)")
    ax[2].plot(x, w["v(xana.inp)"], color=C["g1"], label="inp = preamp input (after 0.9 pF MIM)"); ax[2].legend(loc="upper right", fontsize=7); ax[2].set_ylabel("V")
    ax[3].plot(x, w["v(xana.co)"], color="k", label="co = comparator OTA output"); ax[3].legend(loc="upper right", fontsize=7); ax[3].set_ylabel("V")
    ax[4].plot(x, w["v(clk)"], color=C["p"], label="clk_out (6T Schmitt + buffer)"); ax[4].legend(loc="upper right", fontsize=7); ax[4].set_ylabel("V")
    ax[5].plot(x, w["v(xana.x)"], color="0.55", lw=0.5, label="x (edge differentiator, discharges timer)")
    ax[5].plot(x, w["v(xana.vt)"], color=C["g1"], label="vt (360 kΩ / 0.45 pF timer)")
    ax[5].plot(x, w["v(pause)"], color=C["lm"], lw=1.2, label="pause_out"); ax[5].legend(loc="upper right", fontsize=7); ax[5].set_ylabel("V")
    sigs = [("core_clk", "core_clk (gate level)"), ("u_core.u_rx.pflag", "pflag (async set)"), ("u_core.u_rx.s1", "s1"),
            ("u_core.u_rx.s2", "s2"), ("u_core.ev", "ev (pause ended)")]
    for i, (n, lab) in enumerate(sigs[::-1]): dig(ax[6], V, n, t0, t1, i*1.25, lab)
    # re-reference digital x to ta
    for l in ax[6].get_lines(): l.set_xdata(np.asarray(l.get_xdata()) - (ta - t0)*1e6)
    ax[6].set_yticks([]); ax[6].set_xlabel("µs from reader driver off")
    # annotations from SPICE
    ce, cv = edges(w["t"], w["v(clk)"], 0.9); cr = ce[cv]; g = np.diff(cr); i = int(np.argmax(g))
    pe, pv = edges(w["t"], w["v(pause)"], 0.9)
    txt = (f"last clock edge {(cr[i]-ta)*1e9:.0f} ns after driver off; clock-less {g[i]/T:.2f} cycles\n"
           f"pause_out ↑ {(pe[pv][0]-ta)*1e9:.0f} ns after driver off, ↓ {(pe[~pv][0]-tb)*1e9:.0f} ns after driver on "
           f"(first clock edge {(cr[i+1]-tb)*1e9:.0f} ns after driver on)")
    ax[0].set_title(f"{TL[k_frame]['name']} pause #{k_pause+1}: field decay → clock stop → missing-pulse detector → pflag → ev\n" + txt, loc="left")
    fig.tight_layout(); fig.savefig(fn); plt.close(fig)

def bit_stream(V, ta, tb):
    """bits strobed by bit_vld (a 2-bit event keeps bit_vld high for 2 cycles): sample bit_val mid-cycle"""
    tt, vv = V["u_core.bit_vld"]; bt, bits = [], []
    for i in range(len(tt) - 1):
        if vv[i] == 1 and ta < tt[i] < tb:
            n = int(round((tt[i+1] - tt[i]) / T))
            for q in range(n):
                x = tt[i] + (q + 0.5)*T; bt.append(x); bits.append(int(busval(V, "u_core.bit_val", x)))
    return bt, bits

def fig_frame(V, k_frame=0, fn="fig3_reqa_decode.png"):
    s = TL[k_frame]; ta = s["pauses"][0][0]*T - 3e-6; tb = s["pauses"][-1][1]*T + 25e-6
    fig, ax = plt.subplots(4, 1, figsize=(12, 7.5), sharex=True, gridspec_kw=dict(height_ratios=[1.2, 1, 0.9, 2.4]))
    E = all_env(); m = (E["tc"] >= ta) & (E["tc"] <= tb); x = (E["tc"][m]-ta)*1e6
    ax[0].plot(x, E["tank"][m], color=C["tank"]); ax[0].set_ylabel("tank peak (V)")
    for a, b in s["pauses"]: ax[0].axvspan((a*T-ta)*1e6, (b*T-ta)*1e6, color="#c5d5f0", lw=0, zorder=0)
    ax[1].plot(x, E["pin"][m]*1e3, color=C["pin"]); ax[1].set_ylabel("ua[0] peak (mV)")
    dig(ax[2], V, "afe_pause_r", ta, tb, 0, "pause_out", color=C["lm"]); ax[2].set_yticks([])
    sigs = [("u_core.ev", "ev"), ("u_core.u_rx.in_frame", "in_frame"), ("u_core.sof", "sof"), ("u_core.bit_vld", "bit_vld"),
            ("u_core.bit_val", "bit_val"), ("u_core.eof", "eof"), ("u_core.ferr", "ferr")]
    for i, (n, lab) in enumerate(sigs[::-1]): dig(ax[3], V, n, ta, tb, i*1.25, lab)
    # decoded bits + counts at each ev
    bt, bits = bit_stream(V, ta, tb)
    grp = []
    for x, b in zip(bt, bits):
        if grp and x - grp[-1][0] < 4*T: grp[-1][1] += str(b)
        else: grp.append([x, str(b)])
    for x, b in grp: ax[3].text((x-ta)*1e6, 1.25*len(sigs) + 0.1, b, ha="center", fontsize=8, color="k")
    te, ve = V["u_core.ev"]; evt = te[(ve == 1) & (te > ta) & (te < tb)]
    for x in evt:
        c = busval(V, "rx_cnt", x - 1e-9)
        if c < 2047: ax[2].text((x-ta)*1e6, 0.95, str(c), fontsize=6, ha="center", va="bottom", color="0.3")
    ax[3].set_yticks([]); ax[3].set_xlabel(f"µs from {ta*1e6:.2f} µs")
    exp = s["bits"]
    ax[0].set_title(f"{s['name']} frame as decoded by the gate-level core (modified Miller, counts between pause ends shown above pause_out)\n"
                    f"reader sent {''.join(map(str, exp))}   core decoded {''.join(map(str, bits))}   "
                    f"{'MATCH' if bits == exp else 'MISMATCH'}", loc="left")
    fig.tight_layout(); fig.savefig(fn); plt.close(fig)
    return bits == exp

def reader_rx(k):
    """reader-side decode of reply k from the SPICE reader-coil current"""
    jd = sorted(glob.glob(f"ch/t{k}_*"))
    tcs, zs = [], []
    for d in jd:
        j = json.load(open(f"{d}/job.json")); r = read_raw(f"{d}/out.raw"); t = r["time"] + j["sim"][0]
        a, b = j["nom"]; m = (t >= a - 0.5e-6) & (t <= b)
        tc, z = rdemod.iq_per_cycle(t[m], r["i(vsense)"][m], a)
        mm = (tc >= a) & (tc < b); tcs.append(tc[mm]); zs.append(z[mm])
    tc = np.concatenate(tcs); z = np.concatenate(zs)
    a, mod = rdemod.demod(tc, z)
    # after the window the carrier is steady (no modulation): extend by 256 unmodulated cycles
    pad = 256; tcp = np.r_[tc, tc[-1] + T*np.arange(1, pad + 1)]
    modp = np.r_[mod, np.full(pad, np.median(mod[-64:]))]
    res = rdemod.decode_reply(tcp, modp, tc[0])
    res.update(tc=tc, amp=a, mod=mod)
    return res

def fig_reply(V, k=0, fn="fig4_reply_start.png"):
    lm = orch.lm_on_intervals(orch.lm_events("lm_final.txt"))
    starts = [lm[0][0]] + [b[0] for a, b in zip(lm[:-1], lm[1:]) if b[0] - a[1] > 50e-6]
    ts = starts[k]; t0, t1 = ts - 1.5e-6, ts + 10.5e-6
    w = load_win(t0, t1); x = (w["t"] - ts)*1e6
    fig, ax = plt.subplots(7, 1, figsize=(11, 11), sharex=True, gridspec_kw=dict(height_ratios=[1.6,1,1,1,1,1,1.2]))
    sigs = [("u_core.pend_tx", "pend_tx"), ("u_core.u_tx.cur", "tx bit (cur)"), ("lm", "lm (core)")]
    for i, (n, lab) in enumerate(sigs[::-1]): dig(ax[0], V, n, t0, t1, i*1.25, lab)
    for l in ax[0].get_lines(): l.set_xdata(np.asarray(l.get_xdata()) - (ts - t0)*1e6)
    ax[0].set_yticks([])
    ax[1].plot(x, w["v(lmg)"], color=C["lm"]); ax[1].set_ylabel("ext. LM switch\n(uo[0] → MOSFET)")
    ax[2].plot(x, w["v(tank)"], color=C["tank"]); ax[2].set_ylabel("tag tank (V)")
    ax[3].plot(x, w["v(pin)"], color=C["pin"]); ax[3].set_ylabel("ua[0] pin (V)")
    ax[4].plot(x, w["v(clk)"], color=C["p"]); ax[4].set_ylabel("clk_out (V)")
    ax[5].plot(x, w["v(xana.vt)"], color=C["g1"], label="vt timer"); ax[5].plot(x, w["v(pause)"], color=C["lm"], label="pause_out (must stay 0)")
    ax[5].legend(loc="upper right", fontsize=7); ax[5].set_ylabel("V")
    ax[6].plot(x, w["i(vsense)"]*1e3, color=C["rd"]); ax[6].set_ylabel("reader coil\nI (mA)")
    ax[6].set_xlabel("µs from the first load-modulation edge (start of SOF)")
    s = TL[k]; fdt = (ts - s["pauses"][-1][1]*T)/T
    m = (w["t"] > ts) & (w["t"] < ts + 9.4e-6)
    ce, cv = edges(w["t"], w["v(clk)"], 0.9); cr = ce[cv]; cr = cr[(cr > ts) & (cr < ts + 9.4e-6)]
    tu = np.arange(int(np.ceil(t0/T))*32, int(t1/T)*32) * (T/32)
    pc = np.interp(tu, w["t"], w["v(pin)"]).reshape(-1, 32); pa = (pc.max(1) - pc.min(1))/2
    gc = np.interp(tu, w["t"], w["v(lmg)"]).reshape(-1, 32).mean(1)
    pin_on, pin_off = pa[gc > 0.95].min(), pa[gc < 0.05].max()
    ax[0].set_title(f"Reply to {s['name']}: start of frame. FDT = {fdt:.2f}/fc after the reader's last pause "
                    f"(ISO nominal {1236 if s['bits'][-1] else 1172}/fc)\n"
                    f"ua[0] swing {pin_off*1e3:.0f} mV pk with LM off, ≥ {pin_on*1e3:.0f} mV pk with LM on; clock periods "
                    f"{np.diff(cr).min()/T:.3f}–{np.diff(cr).max()/T:.3f} cycles, vt max {w['v(xana.vt)'][m].max():.2f} V, pause_out max {w['v(pause)'][m].max():.2f} V", loc="left")
    fig.tight_layout(); fig.savefig(fn); plt.close(fig)

def fig_rx(rxs, fn="fig5_reader_rx.png"):
    fig, ax = plt.subplots(len(rxs), 1, figsize=(12, 2.0*len(rxs)))
    for a, (k, r) in zip(ax, enumerate(rxs)):
        x = (r["tc"] - r["t_sof"])*1e6
        a.plot(x, r["amp"]*1e3, color=C["rd"], lw=0.5)
        a.set_ylabel("|I_reader| (mA)")
        exp = TL[k]["reply"]
        a.set_title(f"reader decode of reply to {TL[k]['name']}: {' '.join('%02X'%b for b in r['bytes'])}  "
                    f"(expected {' '.join('%02X'%b for b in exp)}; parity errors {r['parity_errors']}) "
                    f"{'OK' if r['bytes'] == exp else 'MISMATCH'};  modulation depth {(r['amp'].max()-r['amp'].min())/r['amp'].max()*100:.1f} %",
                    loc="left", fontsize=8)
        a.set_xlim(-5, x.max())
    ax[-1].set_xlabel("µs from SOF")
    fig.tight_layout(); fig.savefig(fn); plt.close(fig)


if __name__ == "__main__":
    V = read_vcd("full_final.vcd")
    rx = [reader_rx(k) for k in range(len(TL))]
    for k, r in enumerate(rx):
        exp = TL[k]["reply"]
        print(f"reader RX {TL[k]['name']:13s} {' '.join('%02X'%b for b in r['bytes'])}  {'OK' if r['bytes']==exp else 'MISMATCH'}  "
              f"par_err {r['parity_errors']}  depth {(r['amp'].max()-r['amp'].min())/r['amp'].max()*100:.1f} %")
    overview(V, rx); fig_pause(V); print("frame decode match:", fig_frame(V)); fig_reply(V); fig_rx(rx)
