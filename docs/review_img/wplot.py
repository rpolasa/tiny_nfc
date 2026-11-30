import numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
a=np.load("wave_tt06.npy"); t=a[:,0]*1e6; T0,TP=1.5,2.06
sl=(t>T0-0.6)&(t<T0+TP+0.7)
fig,ax=plt.subplots(4,1,figsize=(11,8),dpi=130,sharex=True,gridspec_kw=dict(height_ratios=[1,1,1,2.2]))
for x in ax: x.axvspan(T0,T0+TP,color="#999",alpha=0.15)
ax[0].plot(t[sl],a[sl,1],lw=0.6,color="#333"); ax[0].set_ylabel("clk_out (V)")
ax[1].plot(t[sl],a[sl,3],lw=1.2,color="#3a6fd8"); ax[1].set_ylabel("MPD\npause_out")
ax[2].plot(t[sl],a[sl,5],lw=1.2,color="#d8823a"); ax[2].set_ylabel("envelope\npause_env")
for c,l,col in [(7,"env",'#d8823a'),(9,"thr (detect / release)",'#3aa05a'),(11,"vz (zero reference)",'#555'),(15,"vzl",'#999')]:
    ax[3].plot(t[sl],a[sl,c],lw=1.1,label=l,color=col)
ax[3].set_ylabel("V"); ax[3].legend(fontsize=8,loc="lower left",ncol=4); ax[3].set_xlabel("time (us)")
fig.suptitle("tt 27 C 1.8 V, 0.6 V pk at the pin, Q = 12, shortest ISO pause 2.06 us (shaded): both detectors, schematic",fontsize=10)
plt.tight_layout(); plt.savefig("waves_tt06.png"); print("ok")
