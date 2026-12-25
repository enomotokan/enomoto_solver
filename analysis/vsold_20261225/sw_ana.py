"""切り分け (札は <腕>_r<回>) の集計: python3 sw_ana.py 結果.jsonl 。
腕ごとに、既定の B に対する比と A に対する比を (秒+10)・ノード数・ノード/秒に分けて出す。組は (種, 回)。
区間は組で引き直す bootstrap の 95% (組を独立とみなす。種で引き直した区間も秒+10 だけ添える)。"""
import json, math, random, sys
R, bad = {}, []
for l in open(sys.argv[1]):
    r = json.loads(l); t, k = r["tag"].rsplit("_r", 1); q = r["result"]
    R[t, r["seed"], k] = q
    if q["status"] != "optimal" or abs(q["objective"] - 15) > 1e-6: bad.append((r["tag"], r["seed"], q["status"], q["objective"]))
def ci(v, g=None):
    r = random.Random(1); g = g or [[x] for x in v]
    b = sorted((lambda c: sum(map(sum, c)) / sum(map(len, c)))(r.choices(g, k=len(g))) for _ in range(10000))
    return f"{math.exp(sum(v)/len(v)):.3f} [{math.exp(b[250]):.3f}, {math.exp(b[9749]):.3f}]"
arms = sorted({k[0] for k in R}); pairs = sorted({k[1:] for k in R})
F = {"秒+10": lambda q: q["time"] + 10, "ノード数": lambda q: q["nodes"], "ノード/秒": lambda q: q["nodes"] / q["time"]}
print(f"{len(R)} 本、組 {len(pairs)}、最適でない・値の違い {len(bad)} {bad}")
for ref in ("B", "A"):
    print(f"\n== {ref} に対する比")
    for a in arms:
        if a == ref: continue
        o = []
        for n, f in F.items():
            v = [math.log(f(R[a, *p]) / f(R[ref, *p])) for p in pairs]; o.append(f"{n} {ci(v)}")
            if n == "秒+10": g = [[x for x, p in zip(v, pairs) if p[0] == s] for s in sorted({p[0] for p in pairs})]; o.append(f"(種で {ci(v, g)})")
        print(f"{a:22s}", "  ".join(o))
print("\n== 秒 (組ごと)", *[f"s{s}r{k}" for s, k in pairs])
for a in arms: print(f"{a:22s}", *[f"{R[a, *p]['time']:5.0f}" for p in pairs])
v = {a: [math.log(R[a, *p]["time"] + 10) for p in pairs] for a in arms}
d = [v[a][i] - v[a][i + 1] for a in arms for i in range(0, len(pairs), 2)]
print(f"\n同じ形・同じ種の 2 回の開き: 秒+10 の比の幾何の標準偏差 {math.exp(math.sqrt(sum(x*x for x in d)/len(d))):.2f} 倍、最大 {math.exp(max(map(abs, d))):.2f} 倍")
