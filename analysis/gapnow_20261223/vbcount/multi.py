"""種 1〜3 をまとめた集計: python3 multi.py 。差 = 閉じ方 (vb) − 閉じ方 (def)。
種の間の揺れは既定だけの種どうしの差で見る。決め方の見積もりは、種ごとの判断をその種の差に当てて平均する。
「種 1 で選んで種 2・3 で見る」は、選んだ種で良く見えただけの分を除くため。"""
import sys; sys.argv = sys.argv[:1]
import sum as S, rule as Q, json
from statistics import mean, stdev
from collections import defaultdict
T = defaultdict(dict)
for s, f in ((1, "res.jsonl"), (2, "res_s2.jsonl"), (3, "res_s3.jsonl")):
    for l in open(S.D / f):
        r = json.loads(l)
        if "def" not in r or "vb" not in r or any(r[a]["status"] == "time_limit" for a in ("vb", "def")): continue
        r["cv"], r["cd"] = S.closed(r, "vb"), S.closed(r, "def")
        if r["cv"] is not None and r["cd"] is not None and (s > 1 or r["vb"]["added_all"]): r["d"] = r["cv"] - r["cd"]; T[r["problem"]][s] = r
F = {p: v for p, v in T.items() if len(v) == 3}
print("3 種そろう", len(F))
for name, sel in (("全部", lambda r: 1), ("p58", lambda r: "p58" in r["sets"]), ("m240", lambda r: "m240" in r["sets"]), ("coll", lambda r: "coll" in r["sets"])):
    X = [v for v in F.values() if sel(v[1])]; m = [mean(v[s]["d"] for s in v) for v in X]; n = len(m)
    print(f"{name}: {n} 問 差の平均 {mean(m):+.4f} ± {stdev(m)/n**.5:.4f} 種ごと", [f"{mean(v[s]['d'] for v in X):+.4f}" for s in (1, 2, 3)],
          "種どうしの差 |def|", f"{mean(abs(v[a]['cd']-v[b]['cd']) for v in X for a, b in ((1,2),(1,3),(2,3))):.4f}", "腕の差 |vb-def|", f"{mean(abs(v[s]['d']) for v in X for s in v):.4f}",
          "3 種とも +1pt", sum(all(v[s]["d"] > .01 for s in v) for v in X), "3 種とも −1pt", sum(all(v[s]["d"] < -.01 for s in v) for v in X), "秒", f"{S.gm([(v[s]['vb']['time']+1)/(v[s]['def']['time']+1) for v in X for s in v]):.3f}")
o = sorted(F.values(), key=lambda v: -mean(v[s]["d"] for s in v))
for v in o[:28] + o[-22:]:
    r = v[1]; print(f"{r['problem']:26s} {'/'.join(r['sets']):10s} 本 {r['vb']['added_all']:7d} " + " ".join(f"{v[s]['cd']:.2f}→{v[s]['cv']:.2f}" for s in (1, 2, 3)) + f" 平均 {mean(v[s]['d'] for s in v):+.3f} 秒 {S.gm([(v[s]['vb']['time']+1)/(v[s]['def']['time']+1) for s in v]):.2f}")
for name, lo in (("種 1 で +1pt 超", 1), ("種 1 で −1pt 超", -1)):
    X = [v for v in F.values() if v[1]["d"] * lo > .01]; print(name, len(X), "種 1", f"{mean(v[1]['d'] for v in X):+.3f}", "種 2・3", f"{mean((v[2]['d']+v[3]['d'])/2 for v in X):+.3f}")
def table(X, title):
    A = [v[s] for v in X for s in v]; g = sum(max(r["d"], 0) for r in A); h = -sum(min(r["d"], 0) for r in A)
    print(f"{title}: 得 {g/3:.2f} 害 {h/3:.2f} (種あたりの和)")
    for n, f in Q.RULES.items():
        for k in (1, 2):
            K = [r for r in A if f(r, k)]; a = sum(max(r["d"], 0) for r in K); b = -sum(min(r["d"], 0) for r in K)
            print(f"  {n:18s} k={k} 続ける {len(K)/len(A):4.0%} 得 {a/g:4.0%} 害 {b/h:4.0%} 差し引き/種 {(a-b)/3:+.2f}")
table(list(F.values()), "全部"); big = [v[1]["problem"] for v in o[:2]]
table([v for v in F.values() if v[1]["problem"] not in big], "上位 2 問を除く " + ",".join(big))
f = lambda r: Q.RULES["両方を試す: 界の伸び÷分離の手間"](r, 1)
for name, sel in (("全部", lambda r: 1), ("p58", lambda r: "p58" in r["sets"]), ("m240", lambda r: "m240" in r["sets"]), ("coll", lambda r: "coll" in r["sets"])):
    for t, no in (("", ()), ("、595904 を除く", ("neos-595904",))):
        m = [mean(v[s]["d"] * f(v[s]) for s in v) for p, v in F.items() if sel(v[1]) and p not in no]
        print(f"両方を試す k=1、{name}{t}: {len(m)} 問 平均 {mean(m):+.4f} ± {stdev(m)/len(m)**.5:.4f}")
for lo in (1, -1): print("3 種とも" + ("上がる" if lo > 0 else "下がる") + "問題で続ける種の数", {p: sum(f(v[s]) for s in v) for p, v in F.items() if all(v[s]["d"] * lo > .01 for s in v)})
