import csv, glob, math
rows = []
for f in glob.glob("q*_a*_*.csv"): rows += list(csv.DictReader(open(f)))
for f in ("../res3/ad_main_tt.log",): pass
# Q = 12 reference (same bench, res3)
rows += [dict(zip("corner,temp,vdd,amp,Q,mode,ext,I_uA,mp_false,mp_detect_us,mp_margin_us,mp_release_after_pause_end_ns,mp_release_after_first_edge_ns,env_false,env_detect_us,env_margin_us,env_release_after_pause_end_ns,env_release_after_first_edge_ns".split(","), l.split(","))) for l in
         ["tt,27,1.8,0.6,12.0,ad,,69.95,False,1.514,0.546,38.1,0.6,False,0.557,1.503,262.4,224.9", "tt,27,1.8,0.3,12.0,ad,,69.96,False,1.291,0.769,39.6,0.6,False,0.817,1.243,272.1,233.1"]
         if not any(r["Q"] in ("12.0", "12") and r["amp"] == l.split(",")[3] and r["mode"] == "ad" for r in rows)]
w = 8.5199e7
rows.sort(key=lambda r: (r["mode"], -float(r["amp"]), float(r["Q"])))
print("mode amp  Q  tau_ns | env: false det_us margin_us rel_ns | mpd: false det_us margin_us rel_ns")
for r in rows:
    print(f'{r["mode"]:3s} {r["amp"]:4s} {float(r["Q"]):4.0f} {2*float(r["Q"])/w*1e9:6.0f} | {r["env_false"]:5s} {r["env_detect_us"]:6s} {r["env_margin_us"]:6s} {r["env_release_after_pause_end_ns"]:6s} | {r["mp_false"]:5s} {r["mp_detect_us"]:6s} {r["mp_margin_us"]:6s} {r["mp_release_after_pause_end_ns"]:6s}')
