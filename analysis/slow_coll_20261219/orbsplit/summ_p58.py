"""p58run.py の結果 (既定 res_p58.jsonl、D = 既定・BA = 試作 B+A) をスレッド数ごとにまとめる:
python analysis/slow_coll_20261219/orbsplit/summ_p58.py [結果]
- 時間の比 BA/D は 1 秒ずらしの幾何平均 (時間切れは上限の秒)。区間は問題を引き直す 2000 回のブートストラップの 95%。
- 解けた数、目的値の食い違い (両方 optimal で 1e-6 (相対) を超える差) を出す。"""
import json, math, random, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_p58.jsonl")]
by = defaultdict(dict)
for r in rows:
    cfg, th = r["cfg"].rsplit("_t", 1)
    by[(th, r["problem"])][cfg] = r["result"]
def secs(x, tl):
    return min(x.get("time") or tl, tl) if x.get("status") == "optimal" else tl
for th in sorted({k[0] for k in by}):
    pairs = [(p, d["D"], d["BA"]) for (t, p), d in by.items() if t == th and "D" in d and "BA" in d]
    if not pairs:
        continue
    tl = max(max((x.get("time") or 0) for _, a, b in pairs for x in (a, b)), 1.0)
    lr = [math.log((secs(b, tl) + 1) / (secs(a, tl) + 1)) for _, a, b in pairs]
    g = math.exp(sum(lr) / len(lr))
    random.seed(1)
    bs = sorted(math.exp(sum(random.choice(lr) for _ in lr) / len(lr)) for _ in range(2000))
    sol = (sum(a.get("status") == "optimal" for _, a, _ in pairs), sum(b.get("status") == "optimal" for _, _, b in pairs))
    bad = [p for p, a, b in pairs if a.get("status") == "optimal" and b.get("status") == "optimal"
           and abs(a["objective"] - b["objective"]) > 1e-6 * max(1.0, abs(a["objective"]))]
    print(f"== {th}T: {len(pairs)} 問、BA/D {g:.3f} [{bs[50]:.3f}, {bs[1949]:.3f}]、解けた D {sol[0]} / BA {sol[1]}、目的値の食い違い {bad}")
    for p, a, b in sorted(pairs, key=lambda x: math.log((secs(x[2], tl) + 1) / (secs(x[1], tl) + 1))):
        r = (secs(b, tl) + 1) / (secs(a, tl) + 1)
        if abs(math.log(r)) > math.log(1.25):
            print(f"  {p:28s} D {a.get('status')} {secs(a, tl):.1f} 秒 {a.get('nodes')} ノード || BA {b.get('status')} {secs(b, tl):.1f} 秒 {b.get('nodes')} ノード (比 {r:.2f})")
