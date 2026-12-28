"""元の並びで門 h が開いた問題の損の確かめの作業表。defh/nodes.jsonl で「並べ直す」になり、既定と =0 のどちらかが 60 秒で解けた (不能の証明を含む) 問題 × 種 1〜5 × (既定・=0)、1T・120 秒、先後は入れ替え。"""
import json
D = {}
for r in map(json.loads, open("defh/nodes.jsonl")): D.setdefault(r["p"], {})[r["v"]] = r
O = {p: d for p, d in D.items() if d["def"]["gate"] == "open"}
R = {p for p, d in O.items() if any("use reordered" in x for x in d["def"]["ro"])}
S = sorted(p for p in R if any(d["status"] in ("optimal", "infeasible") for d in O[p].values()))
A = [("gl1_h", {}), ("gl1_0", {"ENOMOTO_MIP_REORDER": "0"})]; J = []
for s in range(1, 6):
    for i, p in enumerate(S): J += [[p, s, 120, t, {"THREADS": 1, **e}] for t, e in (A if (i + s) % 2 else A[::-1])]
json.dump(J, open("gateloss/jobs_t1.json", "w"))
print("開いた", len(O), "| 並べ直す", len(R), "| 流す", len(S), "| 本数", len(J)); print("並べ直すが、どちらも 60 秒で解けない", sorted(R - set(S))); print("開いても元の並びを使う", sorted(set(O) - R))
P58 = {j[0] for j in json.load(open("clqcap/jobs_p58.json"))}; print("P58 で並べ直す", sorted(R & P58), "| P58 で開く", sorted(set(O) & P58))
