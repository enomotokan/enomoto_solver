"""b7 の 1T が既定と同じ道筋か (4T だけの値の確かめ)。python3 cmp_b7t1.py"""
import gzip, json, re
R = [json.loads(l) for f in ("res_s1t.jsonl", "res_top1.jsonl") for l in open(f)]
g = {(r["tag"], r["problem"], r["seed"]): r["result"] for r in R}
def tk(t, p, s): return re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"logs/{t}_{p}_s{s}.log.gz", "rt").read(), re.M)[-1:]  # 根で終わると行がない
ok = tl = 0
for (t, p, s), r in sorted(g.items()):
    if t != "b7t1": continue
    a = g["t0", p, s]
    if "optimal" not in (a["status"], r["status"]): tl += 1; continue
    x, y = tk("t0", p, s), tk("b7t1", p, s)
    if a["nodes"] == r["nodes"] and a["objective"] == r["objective"] and x == y: ok += 1
    else: print("違い", p, a["status"], r["status"], a["nodes"], r["nodes"], a["objective"], r["objective"], x, y)
print("一致", ok, "両方時間切れ", tl)
