"""表 b を分ける小さな表の集計: python3 ana_bsplit.py res_bsplit_GU3W.jsonl
- 問題・種ごとに 4 腕の秒とノード数を並べる。秒は時間切れなら上限 (300)。
- 問題ごとに、腕 / post の比 ((秒 + 10) の相乗平均、種 1〜3) を出す。1 より小さいと戻した腕が速い。"""
import json, math, sys
ARMS = ["post", "fcn", "ib0", "both"]
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); x = r["result"]; ok = x.get("status") == "optimal"
        R.setdefault(r["problem"], {}).setdefault(r["seed"], {})[r["tag"].split("_", 1)[1]] = (
            x.get("time") if ok else r["tl"], x.get("nodes"), ok)
for p, S in R.items():
    print(f"== {p}")
    for s in sorted(S):
        print(f"  種 {s}: " + "  ".join(f"{a} {S[s][a][0]:6.1f}s {S[s][a][1]:>7}" + ("" if S[s][a][2] else "!") for a in ARMS if a in S[s]))
    ss = [s for s in S if all(a in S[s] for a in ARMS)]
    if ss:
        print("  腕 / post: " + "  ".join(f"{a} {math.exp(sum(math.log(S[s][a][0] + 10) - math.log(S[s]['post'][0] + 10) for s in ss) / len(ss)):.2f}" for a in ARMS[1:]) + f"  (種 {len(ss)} 個)")
lr = {a: [] for a in ARMS[1:]}
for p, S in R.items():
    ss = [s for s in S if all(a in S[s] for a in ARMS)]
    for a in lr:
        if ss: lr[a].append(sum(math.log(S[s][a][0] + 10) - math.log(S[s]["post"][0] + 10) for s in ss) / len(ss))
print("5 問の相乗平均 腕 / post: " + "  ".join(f"{a} {math.exp(sum(v)/len(v)):.3f}" for a, v in lr.items() if v))
