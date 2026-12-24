"""作り直した b2 (crow1・cppz・kfrac・kmax) の P58 1T 300 秒: python3 mkjobs8.py → jobs8.json (種 3・4)
版は a31a2cbfd の作業木。NC4 (6 個の形) で道筋が変わったか時間切れだった問題だけ。どれも既定が隣。両方時間切れの問題は比 1 になるので、
道筋が変わりうるものだけ測る: 既定か NC4_b2 のどちらかが最適で終わった問題は回し、両方時間切れの問題は省く (解けるようになる見込みは見ない)。"""
import json
J = []
for s, f in ((3, "res4.jsonl"), (4, "res4_s4_FVQq.jsonl")):
    R = {(r["problem"], r["tag"][4:]): r["result"] for r in map(json.loads, open(f)) if r["seed"] == s}
    for p in dict.fromkeys(p for p, a in R if a == "b2"):
        if R[p, "def"]["status"] == R[p, "b2"]["status"] == "time_limit": continue
        J += [[p, "ours", s, 300, "NC8_def", {}], [p, "ours", s, 300, "NC8_b2", {"ENOMOTO_MIP_NOCONST": "crow1,cppz,kfrac,kmax"}]]
json.dump(J, open("jobs8.json", "w")); print(len(J), [(j[0], j[2]) for j in J[::2]])
