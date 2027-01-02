"""段 4 の集計: python3 anal4.py <1|4> <結果.jsonl,..>。読み方は README 4.8 (結果を見る前に書いた)。
y(問題, 走) = log(秒 + 10) を q33・q34 で平均。手の効き = (入れた 8 走の平均) − (抜いた 8 走の平均)。問題ごとに出し、65 問で平均する。幅は問題を塊にしたブートストラップ 95%。
1T は使い回し: 走の組を、その問題で当たる手だけに縮めて、その走の値を引く。当たらない手の効きは 0 と置く (M は 1T で 0)。"""
import json, math, random, sys
import doe
T = int(sys.argv[1]); D = {}
for f in sys.argv[2].split(","):
    for d in map(json.loads, open(f)):
        k = d["p"], d["q"], d["arm"]; assert d["T"] == T and k not in D, k; D[k] = d
hit = json.load(open("hit.json"))["hit"]; L = doe.L; R = doe.runs; free = [c for c in range(1, 16) if c not in doe.cols]
ok = lambda d: d["status"] in ("optimal", "infeasible"); y = lambda d: math.log((min(d["time"], 300) if ok(d) else 300) + 10)
red = lambda x, p: ("".join(a for a in x if a != "M" and p in hit[a]) or "def") if T == 1 else x
A = json.load(open("share.json"))["s4"]; P = [p for p in sorted(A) if all((p, q, z) in D for q in ("q33", "q34") for z in [red(x, p) for x in R] + ["def", "def2"])]
print(f"{T}T: 問題 {len(P)}/{len(A)}、走 {len(D)}、異常", [k for k, d in D.items() if d["status"] not in ("optimal", "infeasible", "time_limit")])
Y = lambda p, x: (y(D[p, "q33", x]) + y(D[p, "q34", x])) / 2
rows = {p: [Y(p, red(x, p)) for x in R] for p in P}; m = lambda v: sum(v) / len(v)
def eff(p, a): return 0.0 if T == 1 and (a == "M" or p not in hit[a]) else m([v for v, x in zip(rows[p], R) if a in x]) - m([v for v, x in zip(rows[p], R) if a not in x])
def col(p, c): s = [(-1) ** bin(k & c).count("1") for k in range(16)]; return m([v for v, z in zip(rows[p], s) if z < 0]) - m([v for v, z in zip(rows[p], s) if z > 0])
def show(name, f, S=None, tail=""):
    V = {p: f(p) for p in (S or P)}; r = random.Random(1); v = list(V.values()); b = sorted(m(r.choices(v, k=len(v))) for _ in range(4000)); w = sorted(V, key=V.get)
    print(f"{name:12s} {math.exp(m(v)):.4f} [{math.exp(b[100]):.4f}, {math.exp(b[3899]):.4f}]", tail, " ".join(f"{p} {math.exp(V[p]):.2f}" for p in w[:3]), "…", " ".join(f"{p} {math.exp(V[p]):.2f}" for p in w[-3:]))
base = lambda p: (Y(p, "def") + Y(p, "def2")) / 2
print("-- 手の効き (65 問の平均。1 未満が速い)")
for a in L:
    n = sum(ok(D[p, q, red(x, p)]) for p in P for q in ("q33", "q34") for x in R if a in x), sum(ok(D[p, q, red(x, p)]) for p in P for q in ("q33", "q34") for x in R if a not in x)
    show(a, lambda p: eff(p, a), tail=f"解けた 入{n[0]} 抜{n[1]}")
print("-- 余りの列 (誤差の目安。組み合わせの効きも混ざる)")
for c in free: show(f"列{c}", lambda p: col(p, c))
print("-- 束の見積もり (効きの和)")
show("全部", lambda p: sum(eff(p, a) for a in L))
for p0 in ("roll3000", "gmu-35-40"): show(f"−{p0[:9]}", lambda p: sum(eff(p, a) for a in L), [p for p in P if p != p0])
print("-- じかの比べ"); show("def2÷def", lambda p: Y(p, "def2") - Y(p, "def")); show("16走÷既定", lambda p: m(rows[p]) - base(p))
for x in R: show(x, lambda p: Y(p, red(x, p)) - base(p))
if T == 4 or True:
    for p, q in [("traininstance6", q) for q in ("q33", "q34")]:
        if (p, q, "H") in D: print("H", p, q, {a: round(math.exp(y(D[p, q, a])) - 10) for a in ("def", "def2", "H")})
