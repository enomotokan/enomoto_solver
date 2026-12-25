"""既定 (tf_d)・割合 0.5 (tf_h)・伸びている間だけ (tp_p) の 3 つを 300 秒の (問題, 種) で比べる。
python3 cmp3.py <tf の res.jsonl,...> <tp の res.jsonl> <tp のログの場所> [腕の札、既定 tp_p]
良・悪は最適値までの差 g の 1% を超える差 (fracsum.py と同じ)。「得」は下界の g の減り (既定 − 腕) の合計。"""
import gzip, json, math, sys
from collections import defaultdict
from pathlib import Path
from rate import solu
T = sys.argv[4] if len(sys.argv) > 4 else "tp_p"
D = defaultdict(dict)
for f in sys.argv[1].split(",") + [sys.argv[2]]:
    for l in open(f):
        r = json.loads(l)
        if r["tl"] == 300: D[(r["problem"], r["seed"])][r["tag"]] = r
def g(p, r, k):
    v = solu.get(p, {}).get("value"); x = r["result"].get(k)
    if v is None: return math.nan
    return abs(float(v) - float(x)) / max(1, abs(float(v))) if x is not None and math.isfinite(float(x)) else math.inf
def sg(a, b):
    if a == b or math.isnan(a) or math.isnan(b): return 0
    if not (math.isfinite(a) and math.isfinite(b)): return 1 if math.isfinite(b) else -1
    return 0 if abs(a - b) <= max(1e-6, .01 * max(a, b)) else (1 if b < a else -1)
def why(p, s):
    f = Path(sys.argv[3]) / f"{T}_{p}_ours{'' if s == 1 else f'_s{s}'}.log.gz"
    if not f.exists(): return "-"
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("CUTSTOP"): c = json.loads(l[8:]); return f"{c['reason']} {c['t_loop']:.0f} 秒 {c['rounds']}"
    return "なし"
M = {1: "良", 0: "同", -1: "悪"}; F = lambda x: f"{x:.4g}" if math.isfinite(x) else "なし"
W = {n: [0, 0, 0] for n in ("0.5 下界", "0.5 解", "新 下界", "新 解")}; gain = {"0.5": 0.0, "新": 0.0}; n = 0
print("| 問題 | 種 | 新しい形の根 | 下界 g 既定・0.5・新 | 0.5・新 | 解 g 既定・0.5・新 | 0.5・新 | ノード |\n|---|---|---|---|---|---|---|---|")
for (p, s), x in sorted(D.items()):
    if not {"tf_d", "tf_h", T} <= set(x): continue
    n += 1; B = [g(p, x[t], "bound") for t in ("tf_d", "tf_h", T)]; O = [g(p, x[t], "objective") for t in ("tf_d", "tf_h", T)]
    r = [sg(B[0], B[1]), sg(O[0], O[1]), sg(B[0], B[2]), sg(O[0], O[2])]
    for k, v in zip(W, r): W[k][1 - v] += 1
    if all(map(math.isfinite, B)): gain["0.5"] += B[0] - B[1]; gain["新"] += B[0] - B[2]
    print(f"| {p} | {s} | {why(p, s)} | {'・'.join(map(F, B))} | {M[r[0]]}・{M[r[2]]} | {'・'.join(map(F, O))} | {M[r[1]]}・{M[r[3]]} | {'・'.join(str(x[t]['result'].get('nodes')) for t in ('tf_d', 'tf_h', T))} |")
print(f"\n{n} 対。良・同・悪:", "、".join(f"{k} {v[0]}・{v[1]}・{v[2]}" for k, v in W.items())); print("下界の g の減りの合計:", {k: round(v, 4) for k, v in gain.items()})
print("\n台の違い (既定を同じ台で回し直した tp_c): ")
for (p, s), x in sorted(D.items()):
    if "tp_c" in x and "tf_d" in x: print(f"- {p} 種 {s}: 下界 g {F(g(p, x['tf_d'], 'bound'))} → {F(g(p, x['tp_c'], 'bound'))}、解 g {F(g(p, x['tf_d'], 'objective'))} → {F(g(p, x['tp_c'], 'objective'))}、ノード {x['tf_d']['result'].get('nodes')} → {x['tp_c']['result'].get('nodes')}")
