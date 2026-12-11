"""直す前後の代表 5 問の集計: python analysis/speedup_20261204/fixsumm.py
種 1 の 1T と直す前の 4T は logs/ (9fc6f74e4d、直す前の版) を使い、ほかは logs2/。伸び = (1T + 10) / (4T + 10)、解けない回は 600 秒。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
PS = ["fhnw-binpack4-4", "nw04", "mzzv42z", "supportcase7", "cbs-cta"]
def rd(f):
    t = f.read_text().strip().splitlines()
    r = json.loads(t[-1]); r = r.get("result", r)
    ok = str(r.get("status")).lower() in ("optimal", "infeasible")
    return (min(r.get("time") or 600, 600) if ok else 600.0), ok
def get(p, cfg, s):
    if s == 1 and cfg in ("t1", "t4old"):
        return rd(D / "logs" / f"{p}_t{cfg[1]}.out")
    return rd(D / "logs2" / f"{p}_{cfg}_s{s}.out")
gm = lambda xs: math.exp(sum(map(math.log, xs)) / len(xs))
print("| 問題 | 1T 秒 (種 1/2/3) | 4T 直す前 | 4T 直した後 | 伸び 直す前 → 後 (ずらし幾何平均) |")
print("|---|---|---|---|---|")
allo, alln = [], []
for p in PS:
    r = {c: [get(p, c, s) for s in (1, 2, 3)] for c in ("t1", "t4old", "t4new")}
    f = lambda c: " / ".join(f"{t:.1f}" if ok else "TL" for t, ok in r[c])
    g = lambda c: gm([t + 10 for t, _ in r[c]])
    so, sn = g("t1") / g("t4old"), g("t1") / g("t4new")
    allo.append(so); alln.append(sn)
    print(f"| {p} | {f('t1')} | {f('t4old')} | {f('t4new')} | {so:.2f} → {sn:.2f} |")
print(f"5 問の伸びの幾何平均: {gm(allo):.2f} → {gm(alln):.2f}")
