"""xofull.jsonl の cur (今の動き) と full (押し出しを最後まで) の表: python3 xofull_cmp.py [xofull.jsonl]  (時間切れは打ち切った秒で数える)"""
import json, math, sys
from pathlib import Path
d = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("xofull.jsonl")):
    r = json.loads(l); d.setdefault((r["T"], r["p"]), {})[r["arm"]] = r
for T in (1, 4):
    V = [(p, v["cur"], v["full"]) for (t, p), v in d.items() if t == T and len(v) == 2]
    if not V: continue
    ok = lambda r: r["st"] == "optimal"
    for S, K in (("全部", V), ("動きが変わる問題", [x for x in V if x[1]["log"]])):
        g = lambda s: math.exp(sum(math.log((b["t"] + s) / (a["t"] + s)) for _, a, b in K) / len(K))
        print(f"\n{T}T {S} {len(K)} 問: (秒+1) {g(1):.3f}  (秒+10) {g(10):.3f}  解けた {sum(ok(a) for _, a, _ in K)} → {sum(ok(b) for _, _, b in K)}")
    print("目的値の相対差の最大", max(abs(a["obj"] - b["obj"]) / max(1, abs(a["obj"])) for _, a, b in V if ok(a) and ok(b)), " full で移った問題", [p for p, _, b in V if b["log"]])
    print("| 問題 | 今 | 最後まで | 比 | 移った理由 (今) |\n|---|---|---|---|---|")
    for p, a, b in sorted(V, key=lambda x: (not x[1]["log"], -x[2]["t"] / x[1]["t"])):
        f = lambda r: f"{r['t']:.1f}" if ok(r) else "時間切れ"
        print(f"| {p} | {f(a)} | {f(b)} | {b['t'] / a['t']:.2f} | {'押し出しの上限' if a['log'] else 'なし'} |")
