"""解の更新の出どころの集計。python3 incsrc.py <ログの場所> <res.jsonl,...>
段階: 根のカットまで / 根の解探し (カットの終わりから木の前まで) / 木。g は対数 (g の半減の回数) でなく、段階ごとの終わりの g を出す。前処理の定数項は、最後の更新と結果の目的値の差で直す。"""
import gzip, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
from rate import solu
I = re.compile(r"^MIP:\s+new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[(.*?)\]")
D = defaultdict(dict)
for f in sys.argv[2].split(","):
    for r in map(json.loads, open(f)): D[r["problem"], r["seed"]][r["tag"]] = r["result"]
def read(t, p, s, obj, v):
    f = next((q for q in (Path(sys.argv[1]) / f"{t}_{p}_ours_s{s}.log.gz", Path(sys.argv[1]) / f"{t}_{p}_ours.log.gz") if q.exists()), None)
    ev, cut, alns, tree0 = [], None, 0, None
    for l in gzip.open(f, "rt", errors="replace"):
        if m := I.match(l): ev.append((float(m[3]), float(m[1]), m[4], int(m[2])))
        elif l.startswith("CUTSTOP") and cut is None and '"bg":false' in l and '"restarts":0' in l: cut = json.loads(l[8:])["t"]
        elif m := re.match(r"MIP: after root heuristics: incumbent .*\(([\d.]+)s\)", l): tree0 = tree0 or float(m[1])
        alns += "ALNS" in l and "new incumbent" not in l
    off = ev[-1][1] - float(obj) if ev and obj is not None else 0
    if abs(off) < 1e-6 * max(1, abs(float(obj or 1))): off = 0
    sgn = -1 if ev and abs(-ev[-1][1] - float(obj or 0)) < 1e-6 * max(1, abs(float(obj or 0))) and off else 1
    G = lambda x: abs((-x if sgn < 0 else x - off) - v) / max(1, abs(v))
    c = cut or 1e9; h = tree0 or 1e9; e = lambda a, b: [(t, G(x), src) for t, x, src, n in ev if a < t <= b]
    return dict(cut=cut, tree0=tree0, a=e(-1, c + .01), b=e(c + .01, h + .01), t=e(h + .01, 1e9), alns=alns)
F = lambda x: "-" if x is None else f"{x:.3g}"
print("| 問題 | 種 | 解の g (最後) 既定 → n | カット終わりの g | 根の解探しの後の g | 木での更新 (回) | 木の始まり (秒) | 根の解探しの決め手 |\n|---|---|---|---|---|---|---|---|")
T = Counter()
for (p, s), x in sorted(D.items()):
    if not {"tn_d", "tn_n"} <= set(x) or (solu.get(p) or {}).get("value") is None: continue
    v = float(solu[p]["value"]); o = [x[t].get("objective") for t in ("tn_d", "tn_n")]
    if None in o: continue
    R = [read(t, p, s, x[t]["objective"], v) for t in ("tn_d", "tn_n")]; g = [abs(float(k) - v) / max(1, abs(v)) for k in o]
    sg = 0 if abs(g[0] - g[1]) <= max(1e-6, .01 * max(g)) else (1 if g[1] < g[0] else -1)
    last = lambda r, *ks: next((r[k][-1][1] for k in ks if r[k]), None)
    M = {1: "良", 0: "同", -1: "悪"}[sg]
    kid = [("木" if r["t"] else "根の解探し" if r["b"] else "カットまで") for r in R]; T[M, kid[0], kid[1]] += 1
    print(f"| {p} | {s} | {F(g[0])} → {F(g[1])} {M} | {' → '.join(F(last(r, 'a')) for r in R)} | {' → '.join(F(last(r, 'b', 'a')) for r in R)} | {' → '.join(str(len(r['t'])) for r in R)} | {' → '.join(F(r['tree0']) for r in R)} | {' → '.join(r['b'][-1][2] if r['b'] else '-' for r in R)} |")
print("\n(良悪, 既定の最後の更新の段階, n の最後の更新の段階):"); [print(k, n) for k, n in T.most_common()]
