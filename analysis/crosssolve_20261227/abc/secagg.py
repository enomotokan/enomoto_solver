"""res_sec の集計: 既定 (s_def) と Q (s_abcd) の秒の比。python3 secagg.py
全体の比は、止めた時計で道筋の変わらなかった組を比 1 として N 組 (×1・q1・q2 の 174 組) に薄めた値。時間切れは 60 秒と数える。"""
import json, math, random
from collections import defaultdict
R = {(r["tag"], r["problem"], r["seed"]): r["result"] for r in map(json.loads, open("res_sec.jsonl"))}
K = sorted({k[1:] for k in R}); N = 174
ok = lambda r: r["status"] == "optimal"
tm = lambda r: r["time"] if ok(r) else 60.0
lr = {k: math.log((tm(R[("s_abcd",) + k]) + 0) / tm(R[("s_def",) + k])) for k in K}
g = lambda v: math.exp(sum(v) / len(v))
print("組", len(K), "終わり方の異常", [(k, r["status"]) for k, r in R.items() if r["status"] not in ("optimal", "time_limit")])
P = defaultdict(list)
for (p, s), v in lr.items(): P[p].append(v)
for p in sorted(P):
    print(f"{p:20s}", "比 %.3f" % g(P[p]), " ".join("%.1f%s/%.1f%s" % (tm(R["s_def", p, s]), "" if ok(R["s_def", p, s]) else "*", tm(R["s_abcd", p, s]), "" if ok(R["s_abcd", p, s]) else "*") for s in (1, 2, 3)), "節点同じ", sum(R["s_def", p, s]["nodes"] == R["s_abcd", p, s]["nodes"] for s in (1, 2, 3)))
for s in (1, 2, 3):
    v = [lr[k] for k in K if k[1] == s]
    print("種", s, "比 %.4f" % g(v), "174 組に薄めて %.4f" % math.exp(sum(v) / N), "解けた数", sum(ok(R["s_def", p, t]) for p, t in K if t == s), sum(ok(R["s_abcd", p, t]) for p, t in K if t == s))
B = defaultdict(list)
for p, v in P.items(): B[p.split("__")[0]].append(sum(v) / len(v))
rnd = random.Random(0); b = sorted(B); bs = []
for _ in range(10000):
    c = [x for q in (rnd.choice(b) for _ in b) for x in B[q]]; bs.append(sum(c) / len(c))
bs.sort()
print("全体 比 %.4f [%.4f, %.4f] (問題ごとの再抽出)" % (g([sum(v) / len(v) for v in P.values()]), math.exp(bs[250]), math.exp(bs[9749])), "174 組に薄めて %.4f" % math.exp(sum(lr.values()) / 3 / N))
print("目的値の食い違い", [k for k in K if ok(R[("s_def",) + k]) and ok(R[("s_abcd",) + k]) and abs(R[("s_def",) + k]["objective"] - R[("s_abcd",) + k]["objective"]) > 1.1e-4 * max(1, abs(R[("s_def",) + k]["objective"]))])
