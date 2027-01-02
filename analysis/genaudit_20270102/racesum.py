"""race.py のまとめ: python3 racesum.py <結果.jsonl> [元の腕] — 問題ごとの秒 (種ごと、> は時間切れ) と (秒+10) の比の幾何平均、誤答 (最適値 solu と比べる)"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; sol = {**json.load(open(W / "analysis/coll2017_20261219/solu.json")), **json.load(open(W / "analysis/rel240g_20261228/solu.json"))}
R = {(r["p"], r["arm"], r["seed"], r["th"]): r for r in map(json.loads, open(sys.argv[1]))}; b = sys.argv[2] if len(sys.argv) > 2 else "def"
for th in sorted({k[3] for k in R}):
    for a in sorted({k[1] for k in R} - {b}):
        L = []; n = {b: 0, a: 0}; bad = []; print(f"\n{th}T {b} 対 {a}")
        for p in dict.fromkeys(k[0] for k in R if k[1] == a and k[3] == th):
            c = {x: [] for x in (b, a)}; o = sol.get(p, {}).get("value"); l = []
            for s in sorted({k[2] for k in R if k[0] == p}):
                q = {x: R.get((p, x, s, th)) for x in (b, a)}
                if not all(q.values()): continue
                for x in (b, a):
                    d = q[x]["res"] or {}; ok = d.get("status") in ("optimal", "infeasible"); n[x] += ok; g = "" if ok or d.get("bound") is None or d.get("objective") is None else f"[{d['bound']:.6g},{d['objective']:.6g}]"; c[x].append(f"{'' if ok else '>'}{q[x]['wall']:.1f}{g}")
                    if ok and o is not None and (d.get("objective") is None or abs(d["objective"] - o) > 2e-4 * (1 + abs(o))): bad.append((p, x, s, d.get("objective"), o))
                l.append(math.log((q[a]["wall"] + 10) / (q[b]["wall"] + 10)))
            if l: L.append(sum(l) / len(l)); print(f"  {p:28s} {' '.join(c[b])} | {' '.join(c[a])} | {math.exp(L[-1]):.3f}")
        if L: print(f"  (秒+10) の比 {math.exp(sum(L) / len(L)):.3f} ({len(L)} 問)、解けた数 {n[b]} → {n[a]}、誤答 {bad}")
