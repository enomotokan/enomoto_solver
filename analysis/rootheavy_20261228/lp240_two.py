"""2 腕 (def・al) の jsonl をまとめる: python3 lp240_two.py <出力.jsonl>…。帯は「既定と明示の内点法 (lp240.jsonl、別の時・元の並び) の速い方」の秒で切る (前の表と同じ)。外れは秒の差の順"""
import json, math, random, sys
from pathlib import Path
X = {r["p"]: r for r in map(json.loads, open(Path(__file__).with_name("lp240.jsonl"))) if r["arm"] == "xo"}
ok = lambda r: r["st"].lower() in ("optimal", "infeasible", "unbounded"); t = lambda r: min(r["t"], 300.0) if ok(r) else 300.0
D = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): D.setdefault((f, r["p"]), {})[r["arm"]] = r
V = [(k[1], v["def"], v["al"]) for k, v in D.items() if len(v) == 2]; print("組", len(V), "片方だけ", [k[1] for k, v in D.items() if len(v) < 2])
def g(Q, s): return math.exp(sum(math.log((t(b) + s) / (t(a) + s)) for _, a, b in Q) / len(Q)) if Q else float("nan")
def ci(Q, s):
    rng = random.Random(1); z = sorted(g([rng.choice(Q) for _ in Q], s) for _ in range(2000)); return z[50], z[-51]
for n, lo, hi in (("全部", 0, 1e9), ("1 秒未満", 0, 1), ("1〜30 秒", 1, 30), ("30 秒超", 30, 1e9)):
    Q = [v for v in V if lo <= min(t(v[1]), t(X[v[0]])) < hi]
    if Q: print(n, len(Q), "秒+1 %.3f (%.3f〜%.3f)" % (g(Q, 1), *ci(Q, 1)), "秒+10 %.3f" % g(Q, 10), "和 %.0f → %.0f" % (sum(t(v[1]) for v in Q), sum(t(v[2]) for v in Q)), "解けた", sum(ok(v[1]) for v in Q), sum(ok(v[2]) for v in Q), "交互に入った", sum(bool(v[2].get("alt")) for v in Q))
print("食い違い", [(p, a["obj"], b["obj"]) for p, a, b in V if ok(a) and ok(b) and (a["st"] != b["st"] or abs(a["obj"] - b["obj"]) > 1e-6 * max(1, abs(a["obj"])))], "片方だけ解けた", [(p, "def" if ok(a) else "al") for p, a, b in V if ok(a) != ok(b)])
W = sorted(V, key=lambda v: t(v[2]) - t(v[1])); print("得", [(p, round(t(a), 1), round(t(b), 1)) for p, a, b in W[:10]]); print("損", [(p, round(t(a), 1), round(t(b), 1)) for p, a, b in W[::-1][:12]])
