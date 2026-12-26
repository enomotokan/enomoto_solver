"""51 問の根の LP: 当方の前処理の後の LP (O、../lpperiter_20261225/screen.jsonl) と HiGHS の前処理の後の LP (H、own_H.jsonl・waihi4.jsonl) を、当方・HiGHS で解いた反復。python tab.py。`>` は時間切れ (100 秒)"""
import json, os
W = os.path.dirname(os.path.abspath(__file__)); T = {}
for r in map(json.loads, open(f"{W}/../lpperiter_20261225/screen.jsonl")):
    if r["arm"] in ("ours", "hph") and "iters" in r: T.setdefault(r["p"], {})["O", "ours" if r["arm"] == "ours" else "hoff"] = r
for f in ("own_H.jsonl", "waihi4.jsonl"):
    for r in map(json.loads, open(f"{W}/{f}")):
        if r["lp"].endswith(".H") and "iters" in r: T.setdefault(r["lp"][:-2], {})["H", r["arm"]] = r
s = lambda r: "-" if not r else ("" if r["status"] == "Optimal" else ">") + f"{r['iters']}・{r['secs']:.0f}" + ("" if r["status"] in ("Optimal", "TimeLimit", "Time limit reached") else r["status"])
q = lambda a, b: "-" if not a or not b or not b["iters"] else ("" if b["status"] == "Optimal" else "(") + ("" if a["status"] == "Optimal" else ">") + f"{a['iters'] / b['iters']:.2f}"
L = []
for p, d in T.items():
    a, b, c, e = (d.get(k) for k in (("O", "ours"), ("O", "hoff"), ("H", "ours"), ("H", "hoff"))); L.append((-(a["iters"] / max(1, e["iters"]) if a and e else 0), p, a, b, c, e))
print("| 問題 | O の行×列・非零 | H の行×列・非零 | O 当方 | O HiGHS | H 当方 | H HiGHS | 自分の LP どうし | O の比 | H の比 |\n|---|---|---|---|---|---|---|---|---|---|")
sz = lambda r, z: f"{r['m']}×{r['n']}・{r[z]}" if r and "m" in r else "-"
for _, p, a, b, c, e in sorted(L): print(f"| {p} | {sz(a, 'nnz')} | {sz(c, 'nz')} | {s(a)} | {s(b)} | {s(c)} | {s(e)} | {q(a, e)} | {q(a, b)} | {q(c, e)} |")
