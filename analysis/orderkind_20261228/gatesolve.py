"""軽くした門 (+ 並べ直し) の秒が、解く秒に占める割合。gatesec.txt の門の秒を、既定の 1T・60 秒 (4T でない) の記録の秒で割る。python3 gatesolve.py > gatesolve.txt
解く秒: ×1 は objub の res_kscan (無ければ res_ro/res_ow3/res_conf の既定)、q は同じ記録の既定。60 秒で解けない物は 60 秒で割るので、本当の割合はそれより小さい。"""
import json, re
T = {}
for f, t in (("../reorder_20261227/res_ro_t1.jsonl", "ro_def"), ("../reorder_20261227/res_ow3_t1.jsonl", "ow3_def"), ("res_conf_t1.jsonl", "kc_def"), ("../objub_20261226/res_kscan.jsonl", "k1sc_1t")):
    for r in map(json.loads, open(f)):
        if r["tag"] == t and r["seed"] == 1 and r["result"].get("time"): T[r["problem"]] = (min(r["result"]["time"], 60), r["result"]["status"].lower() == "optimal")
R = []; miss = []
for l in open("gatesec.txt"):
    m = re.match(r"(\S+) (open|closed) 元の門 ([\d.]+) 秒 → 軽い門 ([\d.]+) 秒 並べ直し (\S+) 前処理 ([\d.]+) 秒", l)
    if not m: continue
    s = float(m[4]) + (0 if m[5] == "-" else float(m[5]))
    if m[1] in T: R.append((100 * s / T[m[1]][0], m[1], m[2], s, *T[m[1]]))
    else: miss.append(m[1])
R.sort(reverse=True); print("数えた", len(R), "記録なし", len(miss), miss)
for x in R[:10]: print(f"{x[1]} {x[2]} 門と並べ直し {x[3]:.2f} 秒 / 解く秒 {x[4]:.1f}{'' if x[5] else ' (時間切れ)'} = {x[0]:.1f}%")
print("5% 超", sum(x[0] > 5 for x in R), "1% 超", sum(x[0] > 1 for x in R))
