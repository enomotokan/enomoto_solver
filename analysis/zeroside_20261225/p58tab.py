"""P58 の時間の損: python3 p58tab.py [ファイル] [TL]。子が始まった問題・道筋の変わった問題、解けた数、(秒+10) の相乗平均の比 (切を 1)、目的値の食い違い。"""
import json, math, sys
from pathlib import Path
F = sys.argv[1] if len(sys.argv) > 1 else "p58.jsonl"; TL = int(sys.argv[2]) if len(sys.argv) > 2 else 60
R = {(r["th"], r["seed"], r["problem"], r["arm"]): r for r in map(json.loads, open(Path(__file__).with_name(F))) if r["tl"] == TL}
gm = lambda x: math.exp(sum(x) / len(x)) if x else float("nan")
for th, s in sorted({k[:2] for k in R}):
    P = [(p, R[th, s, p, "def"], R[th, s, p, "z"]) for t, q, p, a in sorted(R) if (t, q, a) == (th, s, "def") and (th, s, p, "z") in R]
    st = [x for x in P if x[2]["side"]]; ch = [x for x in P if x[1]["sig"] != x[2]["sig"] or x[1]["nodes"] != x[2]["nodes"]]
    q = lambda X: gm([math.log((z["time"] + 10) / (d["time"] + 10)) for _, d, z in X])
    bad = [p for p, d, z in P if d["status"] == z["status"] == "optimal" and abs(d["objective"] - z["objective"]) > 1e-4 * max(1, abs(d["objective"]))]
    print(f"\n{th}T 種 {s}: {len(P)} 問、解けた {sum(d['status'] == 'optimal' for _, d, _ in P)} / {sum(z['status'] == 'optimal' for *_, z in P)}、比 {q(P):.4f}、子が始まった {len(st)} 問 (比 {q(st):.3f})、道筋の変わった {len(ch)} 問、crash {[p for p, d, z in P if 'crash' in (d['status'], z['status'])]}、食い違い {bad}")
    for p, d, z in P:
        if z["side"] or (th == 1 and d["sig"] != z["sig"]):
            i = [x for x in z["incs"] if x[2] == "zero objective"]
            print(f"  {p}: 最初の解 {d.get('first') or -1:.2f}/{z.get('first') or -1:.2f}、値 {d['objective']}/{z['objective']}、{d['status']} {d['time']:.1f}/{z['status']} {z['time']:.1f}、ノード {d['nodes']}/{z['nodes']}、受け取り {i[:1]}")
