"""数え (census.jsonl) の表: python3 tabc.py [入力]。used = 256 問、hold = 調整に使っていない 100 問"""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parent
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else H / "census.jsonl"): r = json.loads(l); R[r["p"]] = r
S = json.load(open(H.parent / "formgen_20270102/sets.json"))
K = [("b", "cont", "連続の境界"), ("b", "int", "整数の境界"), ("b", "fixed", "0-1 の固定"), ("b", "obj", "うち目的のある列"), ("b", "must", "「どれか 1 つは真」の行"), ("bm", "ties", "等式にできる行"), ("r", "gone", "余分な行"), ("c", "coefs", "係数")]
N = {k: [p for p in S[k] if p in R and "b" in R[p]] for k in ("used", "hold")}
for k in N: print(k, "数えた", len(N[k]), "数えられず", [(p, R[p].get("err", "")[:60]) for p in S[k] if p in R and "b" not in R[p]], "まだ", len([p for p in S[k] if p not in R]))
print("| 締まるもの | 256 問: 問題数 (合計) | 100 問: 問題数 (合計) |\n|---|---|---|")
v = lambda p, l, f: R[p].get(l, {}).get(f, 0)
for l, f, t in K: print(f"| {t} |" + "".join(f" {sum(v(p, l, f) > 0 for p in N[k])} ({sum(v(p, l, f) for p in N[k])}) |" for k in N))
hit = lambda p: any(v(p, l, f) for l, f, _ in K if f not in ("must", "obj"))
print("| どれか (「どれか 1 つは真」だけは除く) |" + "".join(f" {sum(map(hit, N[k]))} |" for k in N))
if "-v" in sys.argv[1:] or len(sys.argv) > 2:
    for k in N:
        for p in N[k]:
            if hit(p): print(k, p, R[p]["m"], R[p]["n"], " ".join(f"{f}{v(p, l, f)}" for l, f, _ in K if v(p, l, f)))
