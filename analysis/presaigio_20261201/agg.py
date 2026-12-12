# 種 1 (cmp.jsonl) と種 2〜4 (res_s*.jsonl) を合わせ、問題ごとに既定と FORCEQ_INT を並べる
import json, glob, collections
R = collections.defaultdict(dict)
for f in ["cmp.jsonl"] + sorted(glob.glob("res_s*.jsonl")):
    for l in open(f):
        d = json.loads(l)
        if d["problem"] == "highschool1-aigio": continue
        R[d["problem"]][(d["cfg"], d.get("seed", 1))] = d
def fmt(x):
    if x is None: return "-"
    if isinstance(x, float) and abs(x) == float("inf"): return "inf" if x > 0 else "-inf"
    return f"{x:.6g}"
for p in sorted(R):
    print(f"== {p}")
    for cfg in ("def", "fqi"):
        rs = [R[p][k] for k in sorted(R[p]) if k[0] == cfg]
        print(f"  {cfg}: 種 " + " ".join(str(r.get("seed", 1)) for r in rs))
        print("    解     " + " ".join(fmt(r["final"]["objective"]) for r in rs))
        print("    界     " + " ".join(fmt(r["final"]["bound"]) for r in rs))
        print("    節     " + " ".join(str(r["final"]["nodes"]) for r in rs))
        print("    初解秒 " + " ".join(fmt(r["final"]["first_solution_time"]) for r in rs))
        print("    状態   " + " ".join(r["final"]["status"] for r in rs))
