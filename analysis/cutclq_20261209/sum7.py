"""7 節のまとめ。python sum7.py [時間の結果 res7_t1s1.jsonl] [診断 res7_diag.jsonl]
時間: 印ごとに def と比べて、解けた数・ずらし幾何平均 (秒+1) の比・根の限界 (最良の目的値に近い方をよいとする) の良し悪し。
診断: CLQDIAG の行 (other = ほかのカット、clique = クリークを使ったカット) を問題で足して、効きと LP の行との平行度の平均。"""
import json, math, re, sys
from collections import defaultdict
F = sys.argv[1] if len(sys.argv) > 1 else "res7_t1s1.jsonl"
G = sys.argv[2] if len(sys.argv) > 2 else "res7_diag.jsonl"
rows = [json.loads(l) for l in open(F) if l.strip()]
R = defaultdict(dict)
for r in rows:
    R[r["problem"]][r["tag"]] = r
tags = [t for t in ("cq", "cm", "gb", "lc", "kc") if any(r["tag"] == t for r in rows)]
for t in tags:
    ks = [p for p in R if "def" in R[p] and t in R[p] and R[p]["def"]["result"].get("status") != "crash" and R[p][t]["result"].get("status") != "crash"]
    def tm(r):
        s = r["result"].get("status") in ("optimal", "infeasible")
        return (r["result"]["time"] if s else r["tl"]), s
    sol = {u: sum(tm(R[p][u])[1] for p in ks) for u in ("def", t)}
    sg = {u: math.exp(sum(math.log(tm(R[p][u])[0] + 1) for p in ks) / len(ks)) for u in ("def", t)}
    better = worse = same = 0
    bw = []
    for p in ks:
        objs = [R[p][u]["result"].get("objective") for u in R[p] if R[p][u]["result"].get("objective") is not None]
        a, b = R[p]["def"]["result"].get("root_bound"), R[p][t]["result"].get("root_bound")
        if not objs or a is None or b is None:
            continue
        # 目的値の向き: 目的値が根の限界以上なら最小化
        o = min(objs) if objs[0] >= a - 1e-9 else max(objs)
        da, db = abs(o - a), abs(o - b)
        tol = 1e-6 * (1 + abs(o))
        if db < da - tol:
            better += 1; bw.append((p, "+", a, b, o))
        elif db > da + tol:
            worse += 1; bw.append((p, "-", a, b, o))
        else:
            same += 1
    print(f"{t}: 問題 {len(ks)}  解けた def {sol['def']} {t} {sol[t]}  ずらし幾何平均 def {sg['def']-1:.2f} {t} {sg[t]-1:.2f} 比 {sg[t]/sg['def']:.3f}  根の限界 よい {better} 悪い {worse} 同じ {same}")
    for p in sorted(ks, key=lambda p: -abs(math.log((tm(R[p][t])[0] + 1) / (tm(R[p]["def"])[0] + 1)))):
        m = (tm(R[p][t])[0] + 1) / (tm(R[p]["def"])[0] + 1)
        if m > 1.25 or m < 0.8:
            print(f"   {p:24s} 比 {m:.3f}  {tm(R[p]['def'])[0]:.1f} -> {tm(R[p][t])[0]:.1f}")
    for p, s, a, b, o in bw:
        gap = abs(o - a)
        print(f"   根 {s} {p:22s} {a:.6g} -> {b:.6g} (最良 {o:.6g}、差の閉じ {(abs(o-a)-abs(o-b))/gap if gap else 0:+.3f})")
try:
    drows = [json.loads(l) for l in open(G) if l.strip()]
except FileNotFoundError:
    sys.exit()
pat = re.compile(r"CLQDIAG (\w+): finished cuts (\d+), mean efficacy ([\d.]+), mean max parallelism to LP rows ([\d.]+), >= 0.99 (\d+), >= 0.9 (\d+), mean nonzeros ([\d.]+)")
print("\n診断 (TL 20): 印 種類 問題 カット 効きの平均 平行度の平均 ≥0.99 の割合 ≥0.9 の割合 非零の平均 | 問題ごとの効きの比 (clique/other) の幾何平均")
for t in ["ddef", "dcq", "dcm", "dgb", "dlc", "dkc"]:
    agg = defaultdict(lambda: [0, 0.0, 0.0, 0, 0, 0.0, 0])
    ratio = []
    for r in drows:
        if r["tag"] != t:
            continue
        per = {}
        for k in r["keep"]:
            m = pat.search(k)
            if m:
                name, n = m.group(1), int(m.group(2))
                e, par, n99, n9, nz = float(m.group(3)), float(m.group(4)), int(m.group(5)), int(m.group(6)), float(m.group(7))
                a = agg[name]
                a[0] += n; a[1] += e * n; a[2] += par * n; a[3] += n99; a[4] += n9; a[5] += nz * n; a[6] += n > 0
                per[name] = (n, e)
        if per.get("clique", (0, 0))[0] > 0 and per.get("other", (0, 0))[0] > 0 and per["other"][1] > 0 and per["clique"][1] > 0:
            ratio.append(math.log(per["clique"][1] / per["other"][1]))
    for name in ("other", "clique"):
        a = agg[name]
        if a[0] == 0:
            print(f"  {t:5s} {name:6s} 問題 0")
            continue
        extra = f" | {math.exp(sum(ratio)/len(ratio)):.3f} ({len(ratio)} 問)" if name == "clique" and ratio else ""
        print(f"  {t:5s} {name:6s} 問題 {a[6]:3d} カット {a[0]:8d} 効き {a[1]/a[0]:.4f} 平行度 {a[2]/a[0]:.4f} ≥0.99 {a[3]/a[0]:.3f} ≥0.9 {a[4]/a[0]:.3f} 非零 {a[5]/a[0]:.1f}{extra}")
