"""既定と試作の比べ。python3 tab_k.py res.jsonl 既定の札 試作の札。(秒+10) の幾何平均の比 (問題でまとめた bootstrap の 95% 区間)、時間切れは制限時間。"""
import json, math, random, sys
from collections import defaultdict
R = {(r["problem"], r["seed"], r["tag"]): r for r in map(json.loads, open(sys.argv[1]))}; a, b = sys.argv[2:4]
OK = ("optimal", "infeasible"); G = defaultdict(list); n_act = set(); mv = []; bad = []
def t(r): return min(r["result"].get("time") or r["tl"], r["tl"]) if r["result"]["status"] in OK else r["tl"]
for (p, s, tag), x in sorted(R.items()):
    if tag != a or (p, s, b) not in R: continue
    y = R[p, s, b]; base, _, q = p.partition("__"); g = q or "x1"
    l = math.log((t(y) + 10) / (t(x) + 10)); so = (x["result"]["status"] in OK, y["result"]["status"] in OK)
    G[g].append((base, l, so)); mv.append((l, p, s, t(x), t(y), x["result"].get("nodes"), y["result"].get("nodes"), so))
    if all(so) and abs(x["result"]["objective"] - y["result"]["objective"]) > 1e-6 * max(1, abs(x["result"]["objective"])): bad.append(p)
    for r in (x, y):
        if r["result"]["status"] in ("crash", "hang"): bad.append((p, r["tag"], r["result"]))
def show(name, L):
    if not L: return
    by = defaultdict(list)
    for q, l, _ in L: by[q].append(l)
    ks = sorted(by); rng = random.Random(1); m = lambda K: math.exp(sum(sum(by[k]) for k in K) / sum(len(by[k]) for k in K))
    B = sorted(m(rng.choices(ks, k=len(ks))) for _ in range(4000)) if len(ks) > 1 else [float("nan")] * 4000
    print(f"{name}: n {len(L)} 比 {m(ks):.4f} [{B[100]:.3f}, {B[3899]:.3f}] 解けた {sum(o[0] for *_, o in L)} -> {sum(o[1] for *_, o in L)}")
for g in sorted(G): show(g, G[g])
show("×1+q1+q2", [e for g in ("x1", "q1", "q2") for e in G[g]]); show("nw04 の全部", [e for g in G.values() for e in g if e[0] == "nw04"])
show("×1+q1+q2 (nw04 を除く)", [e for g in ("x1", "q1", "q2") for e in G[g] if e[0] != "nw04"])
print("ノード数が変わった組", sum(m[5] != m[6] for m in mv), "食い違い・異常", bad)
mv.sort(); print("大きく動いた組 (比・問題・種・秒 既定 -> 試作・ノード)")
for m in mv[:14] + mv[-14:]: print(f"  {math.exp(m[0]):.3f} {m[1]} s{m[2]} {m[3]:.1f} -> {m[4]:.1f}  {m[5]} -> {m[6]}")
