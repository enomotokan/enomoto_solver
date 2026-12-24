"""pair.py のまとめ: python3 pairsum.py <jsonl> <前> <後>。問題ごとに (後の秒の幾何平均 / 前の秒の幾何平均)、全体は問題の幾何平均と、対数の比の t の 95% 区間。道筋 (ノード・目的値・LP 反復・ticks) の違いも出す。"""
import collections, json, math, statistics as st, sys
g = collections.defaultdict(lambda: collections.defaultdict(list)); A, B = sys.argv[2:4]
for l in open(sys.argv[1]): r = json.loads(l); g[r["problem"]][r["arm"]].append(r)
R = []; same = 0
for p, d in g.items():
    if not all(r["status"] == "optimal" for a in (A, B) for r in d[a]) or not d[A] or not d[B]: print("解けない回あり", p, [(r["arm"], r["status"], r["time"]) for a in d for r in d[a]]); continue
    k = [{(r["nodes"], r["objective"], r["lp_iters"], r["ticks"]) for r in d[a]} for a in (A, B)]
    if k[0] == k[1] and len(k[0]) == 1: same += 1
    else: print("道筋", p, *k)
    m = [st.mean(math.log(max(r["time"], 1e-3)) for r in d[a]) for a in (A, B)]
    R.append((math.exp(m[1] - m[0]), p, math.exp(m[0]), math.exp(m[1]), len(d[A])))
def ci(x):
    n = len(x); m, s = st.mean(x), st.stdev(x) / math.sqrt(n); t = 1.96 + 2.4 / (n - 1) + 3 / (n - 1) ** 2
    return f"{math.exp(m):.3f} [{math.exp(m - t*s):.3f}, {math.exp(m + t*s):.3f}] ({n} 問)"
print(f"道筋の全部一致 {same} 問"); print("全部", ci([math.log(r[0]) for r in R])); print("前が 1 秒以上", ci([math.log(r[0]) for r in R if r[2] >= 1])); print("秒の合計", round(sum(r[2] for r in R), 1), "→", round(sum(r[3] for r in R), 1))
for q, p, a, b, n in sorted(R): print(f"{p:20s} {a:8.2f} → {b:8.2f}  {q:.3f}")
