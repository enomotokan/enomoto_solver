"""rst.py の結果のまとめ: python rstsum.py <結果.jsonl>"""
import collections, json, sys
R = [json.loads(l) for l in open(sys.argv[1])]; C = collections.Counter
print("走", len(R), dict(C(d["res"] for d in R)), "再スタートのあった走", sum(bool(d.get("k")) for d in R), "問題", len({d["p"] for d in R if d.get("k")}))
for d in R:
    if d["res"] in ("bad", "cut", "unknown", "fail", "timeout"): print(d["p"], d["seed"], d["reo"], d["res"], d.get("status"), d.get("objective"), "下界", d.get("bound"), "最適", d["opt"] if "opt" in d else None, [(e["k"], e["tight"], e.get("r"), e.get("q")) for e in d.get("k", [])], d.get("tail", "")[-150:])
