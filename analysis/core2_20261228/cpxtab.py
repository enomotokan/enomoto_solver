"""CP-SAT の設定の切り分けの表: python cpxtab.py cpx.jsonl res1.jsonl
各腕の 状態・解・下界 (最小化形ではなく元の符号)・秒 と、始めの境界 (前処理だけの下界)、当方の 600 秒の最後の下界を越えた秒。"""
import json, sys
O = {r["problem"]: r["result"] for r in map(json.loads, open(sys.argv[2])) if r["solver"] == "ours"}; last = None
for r in sorted(map(json.loads, open(sys.argv[1])), key=lambda r: r["problem"]):
    p, B = r["problem"], r["bounds"]; o = O[p]
    if p != last: print(f"## {p}: 当方 解 {o['objective']} 下界 {o['bound']} ({o['status']} {o['time']:.0f}s)"); last = p
    num = lambda s: float(s) if s not in ("", "inf", "-inf") else None
    L = [(b[0], num(b[1]), b[3]) for b in B if num(b[1]) is not None]
    x = next((t for t, v, w in L if v > o["bound"] + 1e-6), None)
    print(f"  {r['arm']:8s} {' '.join(r['result'][:4])[:75]:75s} 始め {L[0][1] if L else '-'} ({L[0][0] if L else 0:.1f}s) 当方を越えた {x}")
