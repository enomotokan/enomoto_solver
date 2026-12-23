"""試作 G: rhds と def の P58 の比べの集計。python3 rhds_agg.py def の札 rhds の札 res.jsonl ...
時間の比は (秒+10) の幾何平均 (時間切れは打ち切りの秒)、区間はブートストラップ 95% (4000 回、種 1)。ノード数が同じ問題 (道筋が同じ) を除いた比も出す"""
import json, math, random, sys
A, B = sys.argv[1], sys.argv[2]
R = {}
for f in sys.argv[3:]:
    for l in open(f):
        r = json.loads(l); R[(r["problem"], r["tag"])] = r["result"] | {"tl": r["tl"]}
ps = sorted({p for p, _ in R if (p, A) in R and (p, B) in R})
t = lambda r: min(r.get("time") or r["tl"], r["tl"])
sol = {a: sum(R[(p, a)]["status"] == "optimal" for p in ps) for a in (A, B)}
mis = [p for p in ps if R[(p, A)]["status"] == R[(p, B)]["status"] == "optimal" and abs(R[(p, A)]["objective"] - R[(p, B)]["objective"]) > 1e-6 * max(1, abs(R[(p, A)]["objective"]))]
rat = {p: (t(R[(p, B)]) + 10) / (t(R[(p, A)]) + 10) for p in ps}
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v))
def ci(v):
    random.seed(1); bs = sorted(gm([random.choice(v) for _ in v]) for _ in range(4000)); return bs[100], bs[3899]
ch = [p for p in ps if R[(p, A)].get("nodes") != R[(p, B)].get("nodes")]
print(f"{len(ps)} 問、解けた {sol}、食い違い {mis}、crash {[p for p in ps for a in (A, B) if R[(p, a)]['status'] == 'crash']}")
v = list(rat.values()); print("全部 %.3f [%.3f, %.3f]" % ((gm(v),) + ci(v)))
if ch:
    v = [rat[p] for p in ch]; print(f"ノード数の変わった {len(ch)} 問 " + "%.3f [%.3f, %.3f]" % ((gm(v),) + ci(v)))
for p in sorted(ps, key=lambda p: rat[p]):
    if rat[p] > 1.15 or rat[p] < 1 / 1.15:
        a, b = R[(p, A)], R[(p, B)]
        print(f"  {p} {a['status'][:3]} {t(a):.1f} {a.get('nodes')} → {b['status'][:3]} {t(b):.1f} {b.get('nodes')} ({rat[p]:.3f})")
