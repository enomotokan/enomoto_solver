"""res.jsonl の表: 問題 × スレッド数ごとに 4 腕の秒 (種 1/2、解けなければ 300 秒の時点の目的値)。sgm は both-solved でなく 300 秒で打ち切った秒の幾何平均 (shift 1)"""
import json, math, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(D / (sys.argv[1] if len(sys.argv) > 1 else "res.jsonl"))]
ARMS = ["def", "half", "dbl", "sg"]
t = defaultdict(dict)
for r in R:
    res = r["result"]; ok = res.get("status") == "optimal"
    t[(r["problem"], r["threads"])][(r["arm"], r["seed"])] = (res.get("time", 300) if ok else 300.0, ok, res.get("objective"))
def cell(v):
    if v is None: return "—"
    s, ok, z = v
    return f"{s:.1f}" if ok else f"({z:.6g})" if z is not None else "(解なし)"
for th in (1, 4):
    print(f"\n| 問題 ({th}T) | " + " | ".join(ARMS) + " |\n|---|" + "---|" * len(ARMS))
    lg = defaultdict(list)
    for (p, t_), d in sorted(t.items()):
        if t_ != th: continue
        print(f"| {p} | " + " | ".join(" / ".join(cell(d.get((a, s))) for s in (1, 2)) for a in ARMS) + " |")
        for a in ARMS:
            for s in (1, 2):
                if (a, s) in d and ("def", s) in d:
                    lg[a].append(math.log((d[(a, s)][0] + 1) / (d[("def", s)][0] + 1)))
    print("| sgm (対 def) | " + " | ".join(f"{math.exp(sum(lg[a]) / len(lg[a])):.3f} ({len(lg[a])})" if lg[a] else "—" for a in ARMS) + " |")
