"""行だけ・列だけの並べ替え (README_ow.md 5 節、札 ow_rc) の表"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}; P = []
for r in map(json.loads, open(D / "res_owrc_t1.jsonl")):
    p, _, v = r["problem"].partition("__"); R[p, v] = r["result"]; P += [p] if p not in P else []
V = ["", "n", "q1", "q1r", "q1c", "q2", "q2r", "q2c"]; ok = lambda r: r["status"] == "optimal"
sec = lambda r: (min(r["time"], 60) if ok(r) else 60) + 10
print("| 問題 | ×1 | n | q1 | q1 行だけ | q1 列だけ | q2 | q2 行だけ | q2 列だけ |\n|" + "---|" * 9)
for p in P: print(f"| {p} |", " | ".join((f"{R[p, v]['time']:.1f}" if ok(R[p, v]) else "TL") + f"/{R[p, v].get('nodes')}" for v in V), "|")
g = lambda vs: math.exp(sum(math.log(sec(R[p, v]) / sec(R[p, ""])) for p in P for v in vs) / len(P) / len(vs))
print("| ÷ ×1 |  |", " | ".join(f"{g([v]):.3f}" for v in V[1:]), "|"); print(f"\n両方 {g(['q1', 'q2']):.3f}、行だけ {g(['q1r', 'q2r']):.3f}、列だけ {g(['q1c', 'q2c']):.3f}、n {g(['n']):.3f}")
print("状態:", {r["status"] for r in R.values()}, "、目的値の食い違い:", [p for p in P if (o := [R[p, v]["objective"] for v in V if ok(R[p, v])]) and max(o) - min(o) > 1e-6 * max(1, abs(o[0]))] or "なし")
