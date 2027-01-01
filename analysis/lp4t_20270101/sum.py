"""res.jsonl のまとめ: python3 sum.py [-v]。比は 当方 ÷ HiGHS。時間切れ・参照と違う答えは上限の秒。A は 300 秒で切る"""
import json, math, random, sys
from collections import defaultdict
from pathlib import Path
H = Path(__file__).resolve().parent; W = H.parent / "rootheavy_20261228"; REF = json.load(open(H / "ref.json"))
A = {l.split()[0] for l in open(H / "probs_a.txt")}; OK = ("optimal", "infeasible", "unbounded"); D = defaultdict(dict)
for r in map(json.loads, open(H / "res.jsonl")): D[r["p"], r["pm"]][r["arm"]] = r
def right(r):
    s = r["st"].lower(); w = REF.get(r["p"])
    return s in OK and (not w or s == w[0] and (s != "optimal" or abs(r["obj"] - w[1]) <= 1e-6 * max(1, abs(w[1]))))
def cap(r, full=False): return 300.0 if r["p"] in A and not full else r["tl"]
def ok(r, full=False): return right(r) and r["t"] <= cap(r, full)
def t(r, full=False): return min(r["t"], cap(r, full)) if ok(r, full) else cap(r, full)
def gm(Q, s): return math.exp(sum(math.log((a + s) / (b + s)) for _, a, b in Q) / len(Q))
def ci(Q, s):  # 同じ問題の 2 つの並びは一緒に取り直す
    g = defaultdict(list); [g[q[0]].append(q) for q in Q]; k = list(g); rng = random.Random(1)
    z = sorted(gm([q for _ in k for q in g[rng.choice(k)]], s) for _ in range(2000)); return "%.3f〜%.3f" % (z[50], z[-51])
def line(n, Q, so, sh):
    if Q: print(f"| {n} | {len(Q)} | {gm(Q, 1):.3f} ({ci(Q, 1)}) | {gm(Q, 10):.3f} ({ci(Q, 10)}) | {sum(q[1] for q in Q):.0f}・{sum(q[2] for q in Q):.0f} | {so}・{sh} |")
def tab(ks, x="our", y="hi"):
    ks = [k for k in ks if x in D[k] and y in D[k]]
    return [(k[0], t(D[k][x]), t(D[k][y])) for k in ks], sum(ok(D[k][x]) for k in ks), sum(ok(D[k][y]) for k in ks)
S = {"A 元": [k for k in D if k[0] in A and k[1] == "o"], "A 並べ替え": [k for k in D if k[0] in A and k[1] == "q1"], "B 元": [k for k in D if k[0] not in A and k[1] == "o"], "B 並べ替え": [k for k in D if k[0] not in A and k[1] == "q1"]}
S["A 計"] = S["A 元"] + S["A 並べ替え"]; S["B 計"] = S["B 元"] + S["B 並べ替え"]
def band(k): r = D[k]; return min(t(r["our"]), t(r["hi"])) if "our" in r and "hi" in r else -1
print("| 組 | 数 | (秒+1) (95%) | (秒+10) (95%) | 秒の和 当方・HiGHS | 解けた 当方・HiGHS |\n|---|---|---|---|---|---|")
for n in ("A 元", "A 並べ替え", "A 計", "B 元", "B 並べ替え", "B 計"): line(n, *tab(S[n]))
for g in "AB":
    for n, lo, hi in (("1 秒未満", 0, 1), ("1〜30 秒", 1, 30), ("30 秒以上", 30, 1e9)): line(f"{g} 計、速い方が {n}", *tab([k for k in S[f"{g} 計"] if lo <= band(k) < hi]))
# 1T の記録
o1 = {}
for r in map(json.loads, open(W / "lp240.jsonl")): o1.setdefault(r["p"], {})[r["arm"]] = r
t1 = lambda r: min(r["t"], 300.0) if r["st"].lower() in OK else 300.0; al = {}
for f in ("lp240_it48.jsonl", "lp240_perm1.jsonl"):
    for r in map(json.loads, open(W / f)):
        if r["arm"] == "al": al[r["p"]] = r
P = [p for p in A if p in o1]; sv = lambda f: sum(t1(f(p)) < 300 for p in P)
line("1T の記録: 前の既定 (二段解法だけ)", [(p, t1(o1[p]["def"]), t1(o1[p]["hi"])) for p in P], sv(lambda p: o1[p]["def"]), sv(lambda p: o1[p]["hi"]))
line("1T の記録: 今の既定 (交互。122 問は並べ替えの秒)", [(p, t1(al[p]), t1(o1[p]["hi"])) for p in P if p in al], sum(t1(al[p]) < 300 for p in P if p in al), sv(lambda p: o1[p]["hi"]))
# HiGHS の内点法
K = [k for k in D if "ipx" in D[k] and "hipo" in D[k]]
if K:
    print("\nHiGHS の解き方 (長い問題、秒の比は choose を 1)")
    for a in ("ipx", "hipo"): Q, x, y = tab(K, a, "hi"); print(a, len(Q), "秒+1 %.3f" % gm(Q, 1), "秒+10 %.3f" % gm(Q, 10), "解けた", x, y)
    for n, F in (("choose", ["hi"]), ("ipx", ["ipx"]), ("hipo", ["hipo"]), ("3 つの最小", ["hi", "ipx", "hipo"])):
        Q = [(k[0], t(D[k]["our"]), min(t(D[k][a]) for a in F)) for k in K]; print(f"当方 / {n}: 秒+1 {gm(Q, 1):.3f} ({ci(Q, 1)}) 秒+10 {gm(Q, 10):.3f} 解けた 当方", sum(ok(D[k]["our"]) for k in K), "相手", sum(any(ok(D[k][a]) for a in F) for k in K))
def ev(r):
    e = dict(r.get("ev", [])); w = "単体" if "race_simplex_won" in e else "内点" if "race_ipm_crossover_won" in e else "-"
    return w + " " + " ".join(f"{a}={b}" for a, b in r.get("ev", []) if a in ("presolve_end", "xo_ipm_start", "ipm_end", "basis_end", "simplex_end", "xo_ipm_iters", "race_simplex_won", "race_ipm_crossover_won"))
for n, f in (("2 倍以上の負け", lambda a, b: (a + 1) / (b + 1) >= 2), ("2 倍以上の勝ち", lambda a, b: (b + 1) / (a + 1) >= 2)):
    X = sorted((k for k in D if {"our", "hi"} <= set(D[k]) and f(t(D[k]["our"]), t(D[k]["hi"]))), key=lambda k: -abs(t(D[k]["our"]) - t(D[k]["hi"]))); print(f"\n{n}: {len(X)} 組・{len({k[0] for k in X})} 問")
    for k in X if "-v" in sys.argv else X[:15]: r = D[k]; print(*k, *(f"{a} {t(r[a]):.1f}{'' if ok(r[a]) else '*'}" for a in ("our", "hi", "ipx", "hipo") if a in r), "|", ev(r["our"]) if "負け" in n else "")
print("\n参照と違う答え", [(k, a, r["st"], r.get("obj")) for k, v in D.items() for a, r in v.items() if r["st"].lower() in OK and not right(r)], "\n腕どうしの違い", [k for k, v in D.items() if (lambda Z: len(Z) > 1 and max(Z) - min(Z) > 1e-6 * max(1, abs(Z[0])))([r["obj"] for r in v.values() if r["st"].lower() == "optimal"])])
