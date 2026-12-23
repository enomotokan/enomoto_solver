"""nodesep 5.21: P58 61 問 × =1 (v5p_r1)・=5 (v5p_r5) × 種 1 (60 秒、d21e26d4a) の道筋の一致 (ノード数・目的値・状態) と、
動いた問題だけの (秒 + 10) の相乗平均の比 (残りは 1)。反転の回数は logs/ の RANGECHK の行から。python3 ana_v4p58.py"""
import gzip, json, math, re
R = {}
for l in open("res_v5_FMjE.jsonl"):
    r = json.loads(l)
    if r["tag"].startswith("v5p_"): R[(r["tag"], r["problem"])] = r
pf = re.compile(r"polish calls with flips (\d+)")
def flips(t, p):
    v = None
    for l in gzip.open(f"logs/{t}_{p}_s1_ours.log.gz", "rt", errors="replace"):
        m = pf.search(l)
        if m: v = int(m.group(1))
    return v
P = sorted({p for _, p in R})
same, moved, lr = [], [], []
for p in P:
    a, b = R.get(("v5p_r1", p)), R.get(("v5p_r5", p))
    if not a or not b: continue
    x, y = a["result"], b["result"]
    ta = x["time"] if x["status"] == "optimal" else 60.0
    tb = y["time"] if y["status"] == "optimal" else 60.0
    key = lambda z: (z["status"], z.get("nodes"), z.get("objective"))
    if key(x) == key(y): same.append(p)
    else:
        moved.append((p, x["status"], y["status"], x.get("nodes"), y.get("nodes"), round(ta, 1), round(tb, 1), flips("v5p_r1", p), flips("v5p_r5", p)))
        lr.append(math.log((tb + 10) / (ta + 10)))
print(f"{len(same) + len(moved)} 問、道筋が同じ (状態・ノード・目的値が一致) {len(same)} 問、動いた {len(moved)} 問")
print("| 問題 | 状態 =1 / =5 | ノード =1 / =5 | 秒 =1 / =5 | ノード LP 以外も含む反転 =1 / =5 |")
print("|---|---|---|---|---|")
for m in moved: print(f"| {m[0]} | {m[1]} / {m[2]} | {m[3]} / {m[4]} | {m[5]} / {m[6]} | {m[7]} / {m[8]} |")
n = len(same) + len(moved)
print(f"\n動いた問題の比 {math.exp(sum(lr) / len(lr)) if lr else 1:.3f} ({len(lr)} 問)、残りを 1 とした {n} 問の比 {math.exp(sum(lr) / n):.4f}")
