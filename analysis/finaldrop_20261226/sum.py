"""ab.py の出力を集計する: python3 sum.py ab15_t1.jsonl。秒+10 と RSS の比 (入 ÷ 切) は問題ごとに種の平均を取り、問題を選び直して 95% 区間を出す"""
import json, math, random, sys
R = {}
for l in open(sys.argv[1]): r = json.loads(l); R[r["problem"], r["seed"], r["fd"]] = r
K = sorted({(p, s) for p, s, _ in R if (p, s, 0) in R and (p, s, 1) in R}); g = random.Random(1)
for p, s in K:
    a, b = R[p, s, 0], R[p, s, 1]
    print(p, s, *(f"{x['status']} {x['objective']} {x['best_bound']} n{x['nodes']} {x['sec'] or 0:.1f}s {x['rss'] or 0:.0f}MB |" for x in (a, b)), f"RSS {b['rss'] / a['rss']:.2f}" if a["rss"] and b["rss"] else (a["err"] or b["err"]))
def ci(f, name, keep=lambda a, b: True):
    q = {}
    for p, s in K:
        a, b = R[p, s, 0], R[p, s, 1]
        if a["rss"] and b["rss"] and keep(a, b): q.setdefault(p, []).append(math.log(f(b) / f(a)))
    P = sorted(q); m = lambda ps: math.exp(sum(sum(q[p]) / len(q[p]) for p in ps) / len(ps))
    if P: b = sorted(m(g.choices(P, k=len(P))) for _ in range(4000)); print(f"{name}: {len(P)} 問 {m(P):.3f} [{b[100]:.3f}, {b[3899]:.3f}]")
opt = lambda a, b: a["status"] == b["status"] == "optimal"
ci(lambda r: r["rss"], "RSS の比"); ci(lambda r: r["sec"] + 10, "秒+10 の比 (全部、時間切れは上限の秒)"); ci(lambda r: r["sec"] + 10, "秒+10 の比 (両方最適)", opt); ci(lambda r: r["nodes"] + 10, "ノード数+10 の比 (両方最適)", opt)
print("最適の数 切", sum(R[k + (0,)]["status"] == "optimal" for k in K), "入", sum(R[k + (1,)]["status"] == "optimal" for k in K), "/", len(K))
