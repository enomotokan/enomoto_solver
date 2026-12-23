"""候補 X: 種ごとの最良の腕が種をまたいでそろうか。python3 win.py res_t1_s*.jsonl。最良 = (秒) が最小の腕 (全腕が 5% 以内・全腕が時間切れの組は除く)。
そろう組の数を、種ごとに腕の札を無作為に入れ替えたときの分布と比べる。half・dbl の対数の比の、種をまたぐ相関も出す。"""
import json, math, random, sys, itertools
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)):
        res = r["result"]; R[(r["problem"], r["seed"], r["tag"][7:])] = min(res["time"], r["tl"]) if res["status"] == "optimal" else r["tl"]
A = ["half", "def", "dbl"]; P = list(dict.fromkeys(k[0] for k in R)); S = sorted({k[1] for k in R}); W = {}
for p in P:
    for s in S:
        v = [R[(p, s, a)] + 10 for a in A]
        if max(v) > 1.05 * min(v): W[(p, s)] = v
def agree(W):
    b = {k: v.index(min(v)) for k, v in W.items()}
    return sum(b[(p, s)] == b[(p, t)] for p in P for s, t in itertools.combinations(S, 2) if (p, s) in b and (p, t) in b)
n = sum((p, s) in W and (p, t) in W for p in P for s, t in itertools.combinations(S, 2)); o = agree(W); random.seed(1)
d = [agree({k: random.sample(v, 3) for k, v in W.items()}) for _ in range(5000)]
print("| 問題 | " + " | ".join(f"種 {s}: half/def・dbl/def・最良" for s in S) + " |"); print("|" + "---|" * (len(S) + 1))
for p in P: print(f"| {p} | " + " | ".join((lambda v: f"{v[0]/v[1]:.2f}・{v[2]/v[1]:.2f}・{A[v.index(min(v))] if (p, s) in W else '差なし'}")([R[(p, s, a)] + 10 for a in A]) for s in S) + " |")
print(f"\n種の対で最良がそろった: {o}/{n}、無作為なら平均 {sum(d)/len(d):.1f} (そろう数がこれ以上の確率 {sum(x >= o for x in d)/len(d):.2f})")
for i, a in ((0, "half"), (2, "dbl")):
    xy = [(math.log(W[(p, s)][i] / W[(p, s)][1]), math.log(W[(p, t)][i] / W[(p, t)][1])) for p in P for s, t in itertools.permutations(S, 2) if (p, s) in W and (p, t) in W]
    mx = sum(x for x, _ in xy) / len(xy); print(f"{a}/def の種をまたぐ相関: {sum((x-mx)*(y-mx) for x, y in xy)/sum((x-mx)**2 for x, _ in xy):+.2f}")
