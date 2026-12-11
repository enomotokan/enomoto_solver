"""res_<組>.jsonl を版ごとにまとめる。リポジトリの根から: python analysis/hotfix4_20261211/summ.py 組 [基準の版]
各スレッド数で: 解けた数、shifted geomean (時間、ずらし 10 秒、時間切れは 60)、どの版でも解けた組の時間比 (基準の版に対する幾何平均)、
問題ごとの時間比の最大・最小。focus は問題ごとに 3 回の中央値も出す。"""
import json, math, sys, statistics
from collections import defaultdict
from pathlib import Path

kind = sys.argv[1]
base = sys.argv[2] if len(sys.argv) > 2 else None
R = [json.loads(l) for l in open(Path(__file__).parent / f"res_{kind}.jsonl")]
vers = list(dict.fromkeys(r["ver"] for r in R))
base = base or vers[0]
T = {}
for r in R:
    s = r["result"]
    ok = s.get("status") == "optimal"
    T[(r["problem"], r["ver"], r["threads"], r["seed"], r["rep"])] = (ok, min(s.get("time", 60) or 60, 60) if ok else 60.0, s.get("nodes"))
for th in sorted({r["threads"] for r in R}):
    print(f"## {th}T")
    keys = sorted({(p, s, rp) for (p, v, t, s, rp) in T if t == th})
    for v in vers:
        xs = [T[(p, v, th, s, rp)] for p, s, rp in keys if (p, v, th, s, rp) in T]
        sg = math.exp(sum(math.log(x[1] + 10) for x in xs) / len(xs)) - 10
        both = [(p, s, rp) for p, s, rp in keys if all(T.get((p, w, th, s, rp), (False,))[0] for w in vers)]
        rat = [T[(p, v, th, s, rp)][1] / max(T[(p, base, th, s, rp)][1], 1e-3) for p, s, rp in both if T[(p, base, th, s, rp)][1] > 0.5]
        gm = math.exp(sum(map(math.log, rat)) / len(rat)) if rat else float("nan")
        print(f"{v:7s} 解けた {sum(x[0] for x in xs):4d}/{len(xs)}  sgm {sg:6.2f}  全版で解けた {len(rat)} 組 (0.5 秒超) の時間比 {gm:.4f}")
    if kind == "focus":
        for p in sorted({k[0] for k in keys}):
            row = []
            for v in vers:
                ts = [T[(p, v, th, 1, rp)][1] for rp in (1, 2, 3) if (p, v, th, 1, rp) in T]
                ns = [T[(p, v, th, 1, rp)][2] for rp in (1, 2, 3) if (p, v, th, 1, rp) in T]
                row.append(f"{v} {statistics.median(ts):6.2f}s [{min(ts):.1f}-{max(ts):.1f}] n{statistics.median([n or 0 for n in ns]):.0f}")
            print(f"  {p:10s} " + " | ".join(row))
