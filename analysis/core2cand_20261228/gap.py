"""見ていない問題の比べの集計: python3 gap.py res2.jsonl [res2b.jsonl ...]。隙間の比 (g+0.01)、下界・上限の勝ち負け (差 0.1% 超)。線は README 4 の B。"""
import collections, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(D / f)): R[r["problem"], r["seed"], r["tag"]] = r["result"]
def gap(r):
    if r["status"] == "optimal": return 0.0
    u, l = r["objective"], r["bound"]
    if u is None or l is None: return 1.0
    return min(1.0, abs(u - l) / max(abs(u), abs(l), 1e-9))
def rel(a, b): return None if a is None or b is None else (a - b) / max(abs(a), abs(b), 1e-9)
f = lambda x: "-" if x is None else f"{x:.7g}"
A = collections.defaultdict(list); W = collections.Counter(); S = collections.Counter()
for p, s in dict.fromkeys(k[:2] for k in R):
    d, c = R[p, s, "def"], R[p, s, "c14eh"]
    q = (gap(c) + .01) / (gap(d) + .01); db, du = rel(c["bound"], d["bound"]), rel(c["objective"], d["objective"])
    if p != "neos-4338804-snowy":
        A[p].append(math.log(q))
        for t, r in (("def", d), ("c14eh", c)): S[t] += r["status"] == "optimal"
        for n, x in (("下界", db), ("上限", None if du is None else -du)):
            if x is not None and abs(x) > .001: W[n, "勝ち" if x > 0 else "負け"] += 1
    big = [x is not None and abs(x) > .01 for x in (db, du)]
    best = min((r["objective"] for r in (d, c) if r["objective"] is not None), default=None)
    bad = best is not None and any(r["bound"] is not None and r["bound"] > best + 1e-6 * max(1, abs(best)) for r in (d, c))
    print(f"| {p} | {s} | {f(d['bound'])} | {f(c['bound'])} | {f(d['objective'])} | {f(c['objective'])} | {gap(d):.4f} | {gap(c):.4f} | {q:.3f} | {'種 2' if big[0] != big[1] else ''}{' 誤り?' if bad else ''} |")
g = [sum(v) / len(v) for v in A.values()]
print("相乗平均", round(math.exp(sum(g) / len(g)), 4), len(g), "問", dict(W), "解けた数", dict(S))
