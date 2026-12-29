"""手 A の本計測の表: python3 vlsum.py [res_vl.jsonl]。時間切れは上限の秒で幾何平均に入れる"""
import json, math, sys
R = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "res_vl.jsonl")]
D = {(r["name"].split("-")[0].split("__")[0], r["th"], r["name"].split("_")[-1], r["name"].split("-")[-1].split("_")[0]): r for r in R}
A = ("vs", "ve", "org"); C = ("s1", "s2", "s3", "q240", "q241"); gm = lambda v: math.exp(sum(map(math.log, v)) / len(v))
f = lambda r: f"{r['time']:.1f}" if r["status"] == "optimal" else f"切れ [{r['bound']:.0f}, {r['objective']:.0f}]"
al = {a: [] for a in A}; w = 0; lr = []
for p in sorted({k[0] for k in D}):
    for th in (4, 1):
        print(f"\n{p} {th}T"); T = {a: [] for a in A}
        for c in C:
            x = [D[p, th, c, a] for a in A]; print("|", c, "|", " | ".join(map(f, x)), "|")
            for a, r in zip(A, x): T[a].append(min(r["time"], r["tl"]))
            lr.append(math.log(T["vs"][-1] / T["ve"][-1])); w += lr[-1] > 0
        print("| 幾何平均 |", " | ".join(f"{gm(T[a]):.1f}" for a in A), "|")
        for a in A: al[a] += T[a]
m = sum(lr) / len(lr); s = math.sqrt(sum((x - m) ** 2 for x in lr) / (len(lr) - 1) / len(lr))
print("\n全体", {a: round(gm(al[a]), 1) for a in A}, f"vs/ve {math.exp(m):.3f} (1 標準誤差で {math.exp(m-s):.3f}〜{math.exp(m+s):.3f}) ve が速い組 {w}/{len(lr)}")
print("最適でない・値の違う手 A の走", [r["name"] for r in R if "org" not in r["name"] and (r["status"] != "optimal" or r["objective"] not in (1747, 1473))], "走", len(R))
