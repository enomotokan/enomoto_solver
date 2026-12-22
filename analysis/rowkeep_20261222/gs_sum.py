import json, sys
R = {}
for l in open("analysis/rowkeep_20261222/res_gs_GGo5.jsonl"):
    e = json.loads(l); R[(e["problem"], e["cfg"])] = e["result"]
S = {e["problem"]: e for e in json.load(open("analysis/gapsplit_20261221/summ.json"))}
probs = sorted({p for p, _ in R})
def f(x, d=1):
    return "-" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))
def gap(r):
    o, b = r.get("objective"), r.get("bound")
    if o is None or b is None: return None
    return abs(o - b) / max(1e-9, abs(o)) * 100
print("| 問題 | HiGHS 秒 | def 状態 | def 秒 | def 根下界 | def ノード | def 間隙% | both 状態 | both 秒 | both 根下界 | both ノード | both 間隙% |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
for p in probs:
    a, b = R.get((p, "def_t1")), R.get((p, "both_t1"))
    row = [p, f(S[p]["Th"])]
    for r in (a, b):
        if r is None: row += ["-"] * 5; continue
        row += [r["status"][:4], f(r["time"]), f"{r['root_bound']:.6g}" if r.get("root_bound") is not None else "-", str(r["nodes"]), f(gap(r), 3)]
    print("| " + " | ".join(row) + " |")
