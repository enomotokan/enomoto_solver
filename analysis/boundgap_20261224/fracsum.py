"""根のカットの時間の割合 0.1 (d) と 0.5 (h) の対の表。python3 fracsum.py <ログの場所> <res.jsonl...>
g は |最適値 − 値| / max(1, |最適値|)。最適値の表に無い問題は、その問題の全部の走で一番良い解を物差しにする (* 印)。良・悪は 1% を超える差 (差 1e-6 以内は同じ)。"""
import json, math, sys
from collections import defaultdict
from pathlib import Path
from logparse import _open
from rate import solu
D = defaultdict(dict); best = {}
for f in sys.argv[2:]:
    for l in open(f):
        r = json.loads(l); D[(r["tl"], r["problem"], r["seed"])][r["tag"][-1]] = r
        o = r["result"].get("objective")
        if o is not None: best.setdefault(r["problem"], []).append(float(o))
def cs(r):
    s = "" if r["seed"] == 1 else f"_s{r['seed']}"; f = Path(sys.argv[1]) / f"{r['tag']}_{r['problem']}_ours{s}.log.gz"
    if not f.exists(): return "-"
    for l in _open(f):
        if l.startswith("CUTSTOP"): c = json.loads(l[8:]); return f"{c['reason']} {c['t_loop']:.0f} 秒 {c['rounds']}"
    return "なし"
def sgn(a, b):
    if a == b or math.isnan(a) or math.isnan(b): return 0  # 物差しになる値が無い問題は比べない
    if not math.isfinite(a) or not math.isfinite(b): return 1 if math.isfinite(b) else -1
    return 0 if abs(a - b) <= max(1e-6, .01 * max(a, b)) else (1 if b < a else -1)
T = defaultdict(lambda: [0, 0, 0]); J = {1: "良", 0: "同", -1: "悪"}; F = lambda x: f"{x:.4g}" if math.isfinite(x) else "なし"
print("| 秒 | 問題 | 種 | 根 0.1 | 根 0.5 | 下界 g 0.1 → 0.5 | | 解 g 0.1 → 0.5 | | ノード |\n|---|---|---|---|---|---|---|---|---|---|")
for (tl, p, sd), x in sorted(D.items()):
    if len(x) < 2: continue
    s = solu.get(p, {}).get("value"); mk = ""
    if s is None: mk = "*"; s = min(best.get(p, [math.nan]), key=float)
    s = float(s); g = lambda r, k: abs(s - float(r["result"][k])) / max(1, abs(s)) if r["result"].get(k) is not None and math.isfinite(float(r["result"][k])) else (math.nan if math.isnan(s) else math.inf)
    a, b = x["d"], x["h"]; B = sgn(g(a, "bound"), g(b, "bound")); O = sgn(g(a, "objective"), g(b, "objective")); T[(tl, sd, "下界")][1 - B] += 1; T[(tl, sd, "解")][1 - O] += 1
    print(f"| {tl} | {p}{mk} | {sd} | {cs(a)} | {cs(b)} | {F(g(a, 'bound'))} → {F(g(b, 'bound'))} | {J[B]} | {F(g(a, 'objective'))} → {F(g(b, 'objective'))} | {J[O]} | {a['result']['nodes']} → {b['result']['nodes']} |")
print()
for k, v in sorted(T.items()): print(f"{k[0]} 秒・種 {k[1]}・{k[2]}: 良 {v[0]} 同 {v[1]} 悪 {v[2]}")
