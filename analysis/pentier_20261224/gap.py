"""元の問題の罰金の列 (止める行なし・x を見ない pen_tiers と同じ形、cost_implied は除く) の費用の隣との比の最大: python3 gap.py 問題... (段・最大の比・部品 p の当たり)"""
import json, sys
from pathlib import Path
import numpy as np, highspy
P = sys.argv[1:]; sys.argv[1:] = ["1"]
D = Path(__file__).resolve().parent; sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount"))
import vbcount as V
hit = {}
for f in ("res_cmp.jsonl", "res_p58scan.jsonl"):
    for r in map(json.loads, open(D / f)):
        for q in r["pen"]:
            if q.startswith("PENTIER P: ") and "trials" in q: hit[r["problem"]] = q.split("trials ")[1].split(" [")[0] + " 手間 " + q.split("; ticks ")[1].split()[0]
for p in P or [r["problem"] for f in ("res_p58scan.jsonl",) for r in map(json.loads, open(D / f)) if any("P: " in q for q in r["pen"])] + "neos-983171 neos-935234 neos-933966 trento1".split():
    m, _ = V.fetch(p); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(m)); L = h.getLp(); n = L.num_col_; g = -1. if "Max" in str(L.sense_) else 1.
    c = g * np.array(L.col_cost_); lo, up, rl, ru = (np.array(x) for x in (L.col_lower_, L.col_upper_, L.row_lower_, L.row_upper_)); A = L.a_matrix_; s, I, W = np.array(A.start_), np.array(A.index_), np.array(A.value_); C = np.repeat(np.arange(n), np.diff(s))
    E = (rl == ru)[I]; b = lambda q: np.bincount(C[q], minlength=n); hurt = ~E & np.where(W > 0, np.isfinite(ru[I]), np.isfinite(rl[I])); rel = ~E & ~hurt
    q = (c > 0) & np.isfinite(lo) & (lo < up) & (b(hurt) == 0) & (b(E) <= 1) & (b(rel) + b(E) > 0); u = np.unique(c[q])[::-1]; r = float((u[:-1] / u[1:]).max()) if len(u) > 1 else 1.0
    print(f"{p:22s} 罰金 {q.sum():6d} 段 {len(u):4d} 最大の比 {r:9.2f}  p: {hit.get(p)}", flush=True)
