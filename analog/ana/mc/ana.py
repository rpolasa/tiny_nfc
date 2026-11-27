import csv, sys, numpy as np
for f in sys.argv[1:]:
    R = list(csv.DictReader(open(f)))
    if not R: continue
    print(f"== {f}: {len(R)} samples")
    for k in ["I_uA", "a2_off_mV", "buf_off_mV", "margin_us", "release_ns", "sens_mV"]:
        x = np.array([float(r[k]) for r in R])
        print(f"  {k:11s} mean {x.mean():8.3f}  sd {x.std(ddof=1):7.3f}  min {x.min():8.3f}  max {x.max():8.3f}  mean-3sd {x.mean()-3*x.std(ddof=1):8.3f}  mean+3sd {x.mean()+3*x.std(ddof=1):8.3f}")
    fp = sum(r["false_pause"] == "True" for r in R)
    print(f"  false pauses {fp}/{len(R)};  margin<=0 {sum(float(r['margin_us'])<=0 for r in R)};  sens>15mV {sum(float(r['sens_mV'])>15 for r in R)}")
