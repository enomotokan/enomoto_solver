"""res.jsonl の集計 (秒と、解けない走は下界)。3 腕そろった (問題, 種) だけで、解けなければ上限の秒として比の幾何平均を出す。python3 tab.py [スレッド] [ファイル]"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent; TH = int(sys.argv[1]) if len(sys.argv) > 1 else 1; F = D / (sys.argv[2] if len(sys.argv) > 2 else "res.jsonl")
R = {}
for r in map(json.loads, open(F)):
    if r["th"] == TH: R.setdefault((r["p"], r["s"]), {})[r["arm"]] = r
A = [a for a in ("def", "aw", "a", "r", "ar") if any(a in v for v in R.values())]
sec = lambda r: r["time"] if r["status"] in ("optimal", "infeasible") else r["tl"]
print("| 問題 | 種 | " + " | ".join(A) + " |\n|" + "---|" * (len(A) + 2))
for k in sorted(R):
    print(f"| {k[0]} | {k[1]} | " + " | ".join("—" if a not in R[k] else (f"{R[k][a]['time']:.1f} ({R[k][a]['nodes']})" if R[k][a]["status"] in ("optimal", "infeasible") else f"未 下界 {R[k][a]['bound']:.7g} 解 {R[k][a]['objective']:.7g}" if R[k][a]["bound"] is not None and R[k][a]["objective"] is not None else f"未 {R[k][a]['status']}") for a in A) + " |")
full = [k for k in R if all(a in R[k] for a in A)]
for a in A[1:]:
    q = {k: math.log((sec(R[k][a]) + 1) / (sec(R[k]["def"]) + 1)) for k in full}; per = {}
    for k, v in q.items(): per.setdefault(k[0], []).append(v)
    print(f"\n{a}/def: 幾何平均 {math.exp(sum(q.values()) / len(q)):.3f} ({len(q)} 組、速 {sum(v < 0 for v in q.values())}・遅 {sum(v > 0 for v in q.values())})、問題ごと " + "、".join(f"{p} {math.exp(sum(v) / len(v)):.2f}" for p, v in sorted(per.items(), key=lambda t: sum(t[1]) / len(t[1]))))
