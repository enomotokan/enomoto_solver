"""res_vers_s<種>_JCST.jsonl の old/new を 3 通りの SGM10 比 (new/old) で並べる (HEAD5 の依頼 2026-12-23、JCST)。
使い方: python3 summarize.py [種 ...] (既定 1 2)。
- 全問: 時間切れ・落ちを 300 秒と数えた全問。両方解けた: 両版とも optimal か infeasible。ノード同じ: 両方解けてノード数が同じ。
- 括弧は問題を重複ありで引き直した 95% の区間 (2000 回、乱数の種 0)。種を合わせるときは (問題, 種) を 1 つの組として数える。"""
import json, math, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent
seeds = [int(s) for s in sys.argv[1:]] or [1, 2]
ok = lambda s: s in ("optimal", "infeasible")
R = {}
for s in seeds:
    f = D / f"res_vers_s{s}_JCST.jsonl"
    if not f.exists(): continue
    for l in open(f):
        r = json.loads(l); R[(r["problem"], s, r["arm"])] = r["result"]
keys = sorted({(p, s) for p, s, _ in R if (p, s, "old") in R and (p, s, "new") in R})
def t(x): return x["time"] if ok(x["status"]) else 300.0
def cls(k):
    o, n = R[k + ("old",)], R[k + ("new",)]
    return ok(o["status"]) and ok(n["status"]), ok(o["status"]) and ok(n["status"]) and o.get("nodes") == n.get("nodes")
def lr(k):
    o, n = R[k + ("old",)], R[k + ("new",)]
    return math.log((t(n) + 10) / (t(o) + 10))
def ci(v):
    rng = random.Random(0); m = [sum(rng.choice(v) for _ in v) / len(v) for _ in range(2000)]; m.sort()
    return math.exp(sum(v) / len(v)), math.exp(m[50]), math.exp(m[1949])
def show(name, ks):
    for lab, sel in (("全問", ks), ("両方解けた", [k for k in ks if cls(k)[0]]), ("ノード同じ", [k for k in ks if cls(k)[1]])):
        v = [lr(k) for k in sel]
        if v:
            g, a, b = ci(v); print(f"{name} {lab:6s} n={len(v):3d} {g:.3f} [{a:.3f}, {b:.3f}]")
for s in seeds:
    ks = [k for k in keys if k[1] == s]
    if ks:
        print(f"種 {s}: 解けた数 old {sum(ok(R[k + ('old',)]['status']) for k in ks)} new {sum(ok(R[k + ('new',)]['status']) for k in ks)} / {len(ks)}")
        show(f"種 {s}", ks)
if len(seeds) > 1: show("種 " + "+".join(map(str, seeds)), keys)
