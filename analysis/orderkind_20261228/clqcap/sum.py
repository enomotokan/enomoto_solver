"""長い順のやり直しの集計。python3 clqcap/sum.py 1|4。値は l ÷ 既定、(秒+10) の対数平均、時間切れは上限の秒、95% は問題単位の選び直し。"""
import json, math, random, sys, re, gzip
T = sys.argv[1]; R = {(r["tag"][4:], r["problem"], r["seed"]): r for r in map(json.loads, open(f"clqcap/res_t{T}.jsonl"))}
ok = lambda r: r["result"]["status"].lower() == "optimal"; sec = lambda r: math.log((r["result"]["time"] if ok(r) else r["tl"]) + 10)
def ci(v):
    n = len(v); rnd = random.Random(1); b = sorted(sum(v[rnd.randrange(n)] for _ in v) / n for _ in range(10000)); return f"{math.exp(sum(v)/n):.3f} [{math.exp(b[249]):.3f}, {math.exp(b[9749]):.3f}]"
K = [k[1:] for k in R if k[0] == "l" and ("def",) + k[1:] in R]; P = sorted({p.split("__")[0] for p, s in K}); m = lambda v: sum(v) / len(v)
print("組", len(K), "落ち", [k for k, r in R.items() if r["result"]["status"] not in ("optimal", "time_limit")], "目的の不一致", [k for k in K if ok(R[("l",) + k]) and ok(R[("def",) + k]) and abs(R[("l",) + k]["result"]["objective"] - R[("def",) + k]["result"]["objective"]) > 1e-5])
d = {k: sec(R[("l",) + k]) - sec(R[("def",) + k]) for k in K}
X = {p: m([v for k, v in d.items() if k[0] == p]) for p in P}; H = {p: m([v for k, v in d.items() if k[0].startswith(p + "__q")]) for p in P}
print("×1", ci(list(X.values())), "| h の並び", ci(list(H.values())), "| 2 つの平均", ci([(X[p] + H[p]) / 2 for p in P]), "| 先の決め (1/5・4/5)", ci([X[p] / 5 + H[p] * 4 / 5 for p in P]))
print("解けた 既定→l", sum(ok(R[("def",) + k]) for k in K), sum(ok(R[("l",) + k]) for k in K), "/", len(K))
f = lambda r: f"{r['result']['time']:.0f}" if ok(r) else "TL"
for p in P:
    for n, h in (("×1", 0), ("h", 1)):
        k = sorted((k for k in K if k[0].split("__")[0] == p and ("__q" in k[0]) == bool(h)), key=lambda k: k[1]); g = lambda t, c: m([R[(t,) + x]["result"][c] for x in k])
        print(f"{p[11:]:16s} {n:2s} 比 {math.exp((H if h else X)[p]):.3f} 秒", " ".join(f"{f(R[('def',)+x])}→{f(R[('l',)+x])}" for x in k), f"| LP {g('def','root_lp_value'):.2f}→{g('l','root_lp_value'):.2f} カット後 {g('def','root_bound'):.2f}→{g('l','root_bound'):.2f} | 終わりの下界 {g('def','bound'):.1f}→{g('l','bound'):.1f} 節点 {g('def','nodes'):.0f}→{g('l','nodes'):.0f}")
print("h の並びが 1 つか (広がりと延長の結果の種類の数)")
for p in P:
    S = set()
    for k in K:
        if k[0].startswith(p + "__q"):
            t = gzip.open(f"../removeC_20261224/logs/cl{T}_def_{k[0]}_s{k[1]}.log.gz", "rt", errors="replace").read(); S.add((re.search(r"reordered (\([^)]*\))", t)[1], re.search(r"clique extension: (.*?) \(", t)[1]))
    print(" ", p, len(S))
n = {t: sum("CLQEXT_ORDER l" in gzip.open(f"../removeC_20261224/logs/cl{T}_{t}_{k[0]}_s{k[1]}.log.gz", "rt", errors="replace").read() for k in K) for t in ("def", "l")}; print("やり直しの行", n)
