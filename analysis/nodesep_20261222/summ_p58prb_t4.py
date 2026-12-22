"""P58 4T の def / fn (PRBSIMPLE=fn) を種 1・2 でまとめる。python3 summ_p58prb_t4.py
入力: 種 1 = res_p58prb_t4.jsonl (0:29、HEQ1) + res_p58prb_t4_HsTC.jsonl (29:58)、
      種 2 = res_p58prb_t4s2.jsonl (0:29、HEQ1) + res_p58prb_t4s2_HsTC.jsonl (29:50) + res_p58prb_t4s2_HEQ1b.jsonl (50:58)。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
FILES = {1: ["res_p58prb_t4.jsonl", "res_p58prb_t4_HsTC.jsonl"], 2: ["res_p58prb_t4s2.jsonl", "res_p58prb_t4s2_HsTC.jsonl", "res_p58prb_t4s2_HEQ1b.jsonl"]}
A = ["def", "fn"]
st = lambda r: r["result"]["status"]
sg = lambda xs, s: math.exp(sum(math.log(x + s) for x in xs) / len(xs)) - s
R = {}
for s, fs in FILES.items():
    for f in fs:
        for r in map(json.loads, open(D / f)):
            assert r["seed"] == s and r["threads"] == 4, (f, r["seed"], r["threads"])
            R[(s, r["problem"], r["arm"])] = r
P = sorted({p for _, p, _ in R})
for s in FILES:
    assert all((s, p, a) in R for p in P for a in A), s
    print(f"種 {s}: {len(P)} 問")
    for a in A:
        t = [R[s, p, a]["result"]["time"] for p in P]
        print(f"  {a:3s} 最適 {sum(st(R[s, p, a]) == 'optimal' for p in P)}  58 問の sg10 秒 {sg(t, 10):.2f}  落ち {[p for p in P if st(R[s, p, a]) not in ('optimal', 'time_limit')]}")
    both = [p for p in P if all(st(R[s, p, a]) == "optimal" for a in A)]
    print(f"  両腕とも最適 {len(both)} 問: sg1 秒 " + " / ".join(f"{a} {sg([R[s, p, a]['result']['time'] for p in both], 1):.2f}" for a in A)
          + "  sg10 ノード " + " / ".join(f"{a} {sg([R[s, p, a]['result']['nodes'] for p in both], 10):.0f}" for a in A))
    print("  食い違い", [p for p in both if abs(R[s, p, "def"]["result"]["objective"] - R[s, p, "fn"]["result"]["objective"]) > 1e-6 * max(1, abs(R[s, p, "def"]["result"]["objective"]))])
print("\n種 1・2 を合わせた 116 組")
for a in A:
    t = [R[s, p, a]["result"]["time"] for s in FILES for p in P]
    print(f"  {a:3s} 最適 {sum(st(R[s, p, a]) == 'optimal' for s in FILES for p in P)}  sg10 秒 {sg(t, 10):.2f}")
print("\n秒が 1.3 倍以上・5 秒以上動いた問題 (種 1 def / fn | 種 2 def / fn)")
for p in P:
    t = {s: [R[s, p, a]["result"]["time"] for a in A] for s in FILES}
    if any(max(v) >= 5 and max(v) / max(min(v), 1e-9) >= 1.3 for v in t.values()):
        print(f"  {p:24s}", " | ".join(f"{t[s][0]:6.1f} / {t[s][1]:6.1f}" for s in FILES))
