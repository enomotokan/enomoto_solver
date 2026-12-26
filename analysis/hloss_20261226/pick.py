#!/usr/bin/env python3
"""横並び (../sidebyside_20261224、a705edf3b9、600 秒、種 1、1T) から、HiGHS に負けている問題を差の大きい順に選ぶ → list.json"""
import json, glob, os
H = os.path.dirname(os.path.abspath(__file__)); R = {}
for f in sorted(glob.glob(H + "/../sidebyside_20261224/res_*.jsonl")):
    if "tl1800" in f: continue
    for s in open(f):
        try: r = json.loads(s)
        except ValueError: continue
        if r.get("tl") == 600 and r.get("seed") == 1 and r["cfg"].endswith("_t1") and r.get("result"):
            R.setdefault(r["problem"], {}).setdefault(r["cfg"], r["result"])
ok = ("optimal", "infeasible", "Optimal", "Infeasible")
L = []
for p, c in R.items():
    if len(c) < 2: continue
    d, h = c["def_t1"], c["highs_t1"]
    if h["status"] not in ok: continue
    td = d["time"] if d["status"] in ok else 600.0; th = h["time"]
    if (d["status"] not in ok or td >= 1.5 * th) and td - th >= 1: L.append((p, th, td, d["status"], (td + 10) / (th + 10)))
L.sort(key=lambda t: -t[4])
if __name__ == "__main__":
    print(len(R), "問、両方ある", sum(len(c) == 2 for c in R.values()), "、負け", len(L))
    for t in L: print(f"{t[0]:32s} HiGHS {t[1]:7.1f} 当方 {t[2]:7.1f} {t[3]:12s} 比 {t[4]:.2f}{'  (HiGHS 300 秒超: 除く)' if t[1] > 300 else ''}")
    json.dump([t[0] for t in L if t[1] <= 300][:34], open(H + "/list.json", "w"))
