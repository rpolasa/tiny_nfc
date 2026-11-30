import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.image as mpimg
from matplotlib.patches import Rectangle
W,H=334.88,225.76
fig,ax=plt.subplots(figsize=(11,7.8),dpi=130)
ax.add_patch(Rectangle((0,0),W,H,fill=False,lw=1.5,ec="k"))
ax.add_patch(Rectangle((0,0),127,H,fc="#e8f0fb",ec="none"))
ax.add_patch(Rectangle((127,156),94,H-156,fc="#e8f0fb",ec="none"))
ax.add_patch(Rectangle((127,0),W-127,156,fc="#fdf1e3",ec="none"))
ax.add_patch(Rectangle((221,156),W-221,H-156,fc="#fdf1e3",ec="none"))
for (x,y,w,h,f) in [(130,8,88,142.66,"afe.png"),(224,8,108,203.2,"envpd.png")]:
    ax.imshow(mpimg.imread(f),extent=(x,x+w,y,y+h),zorder=2)
    ax.add_patch(Rectangle((x,y),w,h,fill=False,ec="#444",lw=1,zorder=3))
for x in [5,60,112,131.4,211.4,239.4]:
    ax.add_patch(Rectangle((x,0),1.6,H,fc="#d33",alpha=0.55,ec="none",zorder=4))
ax.text(60,112,"digital: nfc_top + nfc_core\n(std cells, x < 127 um)\n14.8k um2 synthesized\nin 33.7k um2",ha="center",va="center",fontsize=10)
ax.text(174,190,"digital pocket\n94 x 70 um",ha="center",va="center",fontsize=9)
ax.text(174,-9,"u_ana: nfc_afe_ana v4\n88 x 142.66 um at (130, 8)",ha="center",va="top",fontsize=9)
ax.text(278,-9,"u_env: nfc_envpd\n108 x 203.2 um at (224, 8)",ha="center",va="top",fontsize=9)
for x in [30.8+i*(146.7-30.8)/43 for i in range(44)]:
    ax.plot([x,x],[H,H+3],color="#555",lw=0.8)
ax.text(88,H+5,"digital pins ui / uo / uio / clk / rst_n / ena (top edge, x 30.8-146.7)",ha="center",fontsize=8.5)
for x,n in [(152.26,"ua[0]"),(132.94,"ua[1]")]:
    ax.plot([x],[-1.5],marker="^",color="#06c",ms=8,zorder=5); ax.text(x,-26,n,ha="center",fontsize=8.5,color="#06c")
ax.plot([],[],color="#d33",lw=4,alpha=0.55,label="met4 VDPWR stripes (x 5/60/112/131.4/211.4/239.4)")
ax.add_patch(Rectangle((0,0),0,0,fc="#e8f0fb",label="digital region")); ax.add_patch(Rectangle((0,0),0,0,fc="#fdf1e3",label="analog region (FP_OBSTRUCTIONS for std cells)"))
ax.legend(loc="upper center",bbox_to_anchor=(0.5,-0.12),ncol=3,fontsize=8.5,frameon=False)
ax.set_xlim(-5,W+5); ax.set_ylim(-35,H+12); ax.set_aspect("equal"); ax.set_xlabel("x (um)"); ax.set_ylabel("y (um)")
ax.set_title("tiny_nfc v7 tile floorplan (TT analog 2x2, 334.88 x 225.76 um) with the two macro GDS views",fontsize=11)
plt.tight_layout(); plt.savefig("floorplan_v7.png"); print("ok")
