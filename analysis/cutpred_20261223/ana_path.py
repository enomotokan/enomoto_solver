"""省く形の道筋の一致。python3 ana_path.py res_path_*.jsonl > ana_path.md
clock = 検査を時計に数えないだけ、skip1 = さらに証明できる検査を省く。両方が解けた組で状態・ノード・目的値がビット一致かを見る。"""
import json, math, sys
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R[r["problem"], r["tag"]] = r["result"]
P = sorted({k[0] for k in R}); ok = lambda r: r["status"] in ("optimal", "infeasible")
for a, b in (("clock", "skip1"), ("def", "clock"), ("def", "skip1")):
    both = [p for p in P if ok(R[p, a]) and ok(R[p, b])]; f = lambda r: (r["status"], r["nodes"], r.get("objective"))
    bad = [p for p in both if f(R[p, a]) != f(R[p, b])]
    mis = [p for p in both if abs((R[p, a].get("objective") or 0) - (R[p, b].get("objective") or 0)) > 1e-6 * max(1, abs(R[p, a].get("objective") or 0))]
    print(f"\n## {a} と {b}: 両方解けた {len(both)} 問 (解けた数 {sum(ok(R[p, a]) for p in P)} / {sum(ok(R[p, b]) for p in P)})、道筋が一致 {len(both) - len(bad)}、値の食い違い {len(mis)}")
    for p in bad: print(f"- {p}: {R[p, a]['nodes']} → {R[p, b]['nodes']} ノード、{R[p, a]['time']:.1f} → {R[p, b]['time']:.1f} 秒")
    sm = [p for p in both if p not in bad]
    print(f"- 一致した組の秒の和 {sum(R[p, a]['time'] for p in sm):.1f} → {sum(R[p, b]['time'] for p in sm):.1f} (4 本並べなので目安)")
