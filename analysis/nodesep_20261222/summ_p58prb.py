"""P58 プロービングの 3 腕 (res_p58prb.jsonl + res_p58prb_Ewwj.jsonl) をまとめる。python3 summ_p58prb.py"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in ["res_p58prb.jsonl", "res_p58prb_Ewwj.jsonl"]:
    for r in map(json.loads, open(D / f)):
        R[(r["problem"], r["arm"])] = r
A = ["def", "fn", "fnvb"]
P = sorted({p for p, _ in R})
print("問題数", len(P), "行", len(R))
def st(r): return r["result"].get("status")
def sg(xs, s=1.0): return math.exp(sum(math.log(x + s) for x in xs) / len(xs)) - s
for a in A:
    print(a, "最適", sum(st(R[p, a]) == "optimal" for p in P if (p, a) in R), "落ち", sum(st(R[p, a]) not in ("optimal", "time_limit", "infeasible") for p in P if (p, a) in R))
bad = []
for p in P:
    ob = {a: R[p, a]["result"]["objective"] for a in A if st(R[p, a]) == "optimal"}
    if len(ob) > 1 and max(ob.values()) - min(ob.values()) > 1e-6 * max(1, max(abs(v) for v in ob.values())): bad.append((p, ob))
print("最適どうしの目的値の食い違い", bad)
both = [p for p in P if all(st(R[p, a]) == "optimal" for a in A)]
for a in A:
    print(a, f"3 腕とも最適 {len(both)} 問: 秒 sg1 {sg([R[p, a]['result']['time'] for p in both]):.2f}  ノード sg10 {sg([R[p, a]['result']['nodes'] for p in both], 10):.0f}")
print("\n秒が 1.2 倍以上・3 秒以上動いた問題 (def / fn / fnvb の秒と状態、含意、VB)")
for p in P:
    t = [R[p, a]["result"]["time"] for a in A]
    if max(t) >= 3 and max(t) / max(min(t), 1e-9) >= 1.2 or len({st(R[p, a]) for a in A}) > 1:
        print(f"{p:24s}", " ".join(f"{t[i]:6.1f}{st(R[p, a])[0]}" for i, a in enumerate(A)),
              "含意", [R[p, a]["implied"] for a in A[:2]], "VB", R[p, "fnvb"].get("vb_impl"))
print("\n根の下界が動いた問題 (最小化の向きで def との差、相対 1e-6 超)")
for p in P:
    rb = [R[p, a]["result"].get("root_bound") for a in A]
    if None in rb: continue
    sc = max(1, abs(rb[0]))
    if any(abs(x - rb[0]) / sc > 1e-6 for x in rb[1:]):
        print(f"{p:24s}", " ".join(f"{x:.6g}" for x in rb))
