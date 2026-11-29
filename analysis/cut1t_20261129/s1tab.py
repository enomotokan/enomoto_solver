"""段 1 の表: python s1tab.py → 問題ごとに種 1〜3 の旧い既定・新しい既定の秒 (解けなければ TL)、比 (ずらし 10 秒)、3 種とも新しい既定が遅いか。"""
import glob, json, math
from pathlib import Path
D = Path(__file__).resolve().parent
TL, SH = 600.0, 10.0
R = {}
for f in sorted(glob.glob(str(D / "res_s*.jsonl"))):
    for l in open(f):
        if l.strip():
            r = json.loads(l); k = (r["problem"], r["cfg"], r["seed"])
            if k not in R or r["result"].get("status") not in ("crash", "fetch_error"): R[k] = r
def t(r):
    st = str(r["result"].get("status") or "").lower()
    return min(r["result"].get("time") or TL, TL) if st in ("optimal", "infeasible") else TL
def f(x): return "TL" if x >= TL else f"{x:.0f}"
P = sorted({p for p, _, _ in R})
print("| 問題 | 種 1 旧 / 新 | 種 2 旧 / 新 | 種 3 旧 / 新 | 比 (ずらし幾何平均) | 新が遅い種 | 段 2 へ |")
print("|---|---|---|---|---:|---:|---|")
p2 = []
for p in P:
    cells, lr, slow, n = [], 0.0, 0, 0
    for s in (1, 2, 3):
        a, b = R.get((p, "old_t1", s)), R.get((p, "new_t1", s))
        if not a or not b: cells.append("—"); continue
        ta, tb = t(a), t(b); cells.append(f"{f(ta)} / {f(tb)}")
        lr += math.log((tb + SH) / (ta + SH)); n += 1; slow += tb > ta
    ratio = math.exp(lr / n) if n else float("nan")
    go = n == 3 and slow == 3
    if go: p2.append(p)
    print(f"| {p} | {' | '.join(cells)} | {ratio:.2f} | {slow}/{n} | {'○' if go else ''} |")
print("\n3 種とも新が遅い (段 2 へ):", p2)
json.dump(p2, open(D / "p2_candidate.json", "w"))
