"""丸め入りの小さな木: 全種類 (MIX) に対する 全種類 + 丸め (MIX:r)、同じ下界まで。python3 ana_rndtree.py"""
import json, math, collections, statistics as st
from probs import GROUP
need = lambda c, t: next(i for i, v in enumerate(c) if v >= t - 1e-9); g = lambda v: math.exp(st.mean(map(math.log, v))); R = collections.defaultdict(dict)
def eff(r):
    s = 0; o = []
    for v in r["deep"]: s += (v[3] + v[4]) * v[5]; o.append(s)
    return o
for r in map(json.loads, open("gub_tree_rnd.jsonl")):
    if r.get("curve"): R[r["problem"], r["seed"]][r["arm"]] = r
N = {}; print("| 問題 | 群 | 節の比 (種 1・2・3) | 手間の比 | 閉じた % 全種類 | 丸め入り | 節の数 全種類/丸め入り (種 1) | 丸めが選ばれた % |\n" + "|---" * 8 + "|")
for p in dict.fromkeys(k[0] for k in R):
    a, b, A, B, U = [], [], [], [], []
    for s in (1, 2, 3):
        d = R.get((p, s), {})
        if len(d) < 2: continue
        x, y = d["MIX"], d["MIX:r"]; A.append(100 * x["curve"][-1]); B.append(100 * y["curve"][-1]); u = y["use"]; U.append(100 * sum(v for k, v in u.items() if k.startswith("丸め/")) / sum(u.values())); t = min(x["curve"][-1], y["curve"][-1])
        if t < 1e-4: continue
        i, j = need(x["curve"], t), need(y["curve"], t); a.append((j + 1) / (i + 1)); b.append(eff(y)[j] / max(1, eff(x)[i]))
    f = lambda v: "・".join(f"{e:.2f}" for e in v) or "—"; h = lambda v: "・".join(f"{e:.1f}" for e in v); N[p] = (a, b); d = R[p, 1]; print(f"| {p} | {GROUP[p]} | {f(a)} | {f(b)} | {h(A)} | {h(B)} | " + "/".join(str(d[k]["done"]) for k in ("MIX", "MIX:r") if k in d) + f" | {st.mean(U):.0f} |")
for k, nm in ((0, "節"), (1, "手間")):
    v = {p: x[k] for p, x in N.items() if len(x[k]) == 3}; a = [p for p, w in v.items() if max(w) <= 0.8]; b = [p for p, w in v.items() if min(w) >= 1.25]; print(f"{nm}: 3 つの種とも 2 割以上減 {len(a)} {a}、25% 以上増 {len(b)} {b}、幾何平均 {g([g(w) for w in v.values()]):.3f} ({len(v)} 問)")
