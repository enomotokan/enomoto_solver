"""直した形 n (tn_n) と割合 0.5 (tn_h) の直接の比べと、根のカットのループの手間・秒。python3 nvsh.py <res.jsonl,...> <ログの場所>
良 = n のほうが g が 1% 超小さい (1e-6 以内は同じ)。「伸びない組」= 0.5 が既定より下界の g を 1% 超良くしていない組。"""
import gzip, json, sys
from collections import defaultdict
from pathlib import Path
from statistics import median
from rate import solu
D = defaultdict(dict)
for f in sys.argv[1].split(","):
    for r in map(json.loads, open(f)): D[r["problem"], r["seed"]][r["tag"]] = r["result"]
def g(p, r, k):
    v = solu.get(p, {}).get("value"); x = r.get(k)
    return None if v is None else float("inf") if x is None else abs(float(v) - float(x)) / max(1, abs(float(v)))
def sg(a, b): return 0 if a == b or abs(a - b) <= max(1e-6, .01 * max(a, b)) else (1 if b < a else -1)
def cut(t, p, s):
    for f in (f"{t}_{p}_ours_s{s}.log.gz", f"{t}_{p}_ours.log.gz"):
        q = Path(sys.argv[2]) / f
        if q.exists():
            for l in gzip.open(q, "rt", errors="replace"):
                if l.startswith("CUTSTOP"): c = json.loads(l[8:]); return c["tk_loop"] * 1e-9, c["t_loop"], c["reason"], c["rounds"]
W = defaultdict(lambda: [0, 0, 0]); T = defaultdict(list)
print("| 問題 | 種 | 組 | 下界 g 0.5 → n | 解 g 0.5 → n | カットの手間 既定・0.5・n | カットの秒 既定・0.5・n | ノード 既定・0.5・n | n の止まり方 |\n|---|---|---|---|---|---|---|---|---|")
M = {1: "良", 0: "同", -1: "悪"}; F = lambda x: "なし" if x == float("inf") else f"{x:.4g}"
for (p, s), x in sorted(D.items()):
    if not {"tn_d", "tn_h", "tn_n"} <= set(x) or g(p, x["tn_d"], "bound") is None: continue
    b, o = ({t: g(p, x[t], k) for t in x} for k in ("bound", "objective")); C = {t: cut(t, p, s) for t in ("tn_d", "tn_h", "tn_n")}
    grp = "伸びる" if sg(b["tn_d"], b["tn_h"]) > 0 else "伸びない"; sb, so = sg(b["tn_h"], b["tn_n"]), sg(o["tn_h"], o["tn_n"])
    for q in ("全部", grp):
        W[q, "下界"][1 - sb] += 1; W[q, "解"][1 - so] += 1
    if all(C.values()): T[grp].append([C[t][0] for t in ("tn_d", "tn_h", "tn_n")])
    c = lambda i, f: "・".join(format(C[t][i], f) if C[t] else "?" for t in ("tn_d", "tn_h", "tn_n"))
    print(f"| {p} | {s} | {grp} | {F(b['tn_h'])} → {F(b['tn_n'])} {M[sb]} | {F(o['tn_h'])} → {F(o['tn_n'])} {M[so]} | {c(0, '.0f')} | {c(1, '.0f')} | {'・'.join(str(x[t].get('nodes')) for t in ('tn_d', 'tn_h', 'tn_n'))} | {C['tn_n'] and C['tn_n'][2]} |")
print()
for k, v in W.items(): print("n 対 0.5", *k, "良・同・悪", v)
for k, v in T.items(): print(k, len(v), "組: カットの手間の合計 (tick 秒) 既定・0.5・n", [round(sum(c)) for c in zip(*v)], "中央", [round(median(c)) for c in zip(*v)])
