"""res_p58_s*_0_58.jsonl の R と J の比べ (道筋の一致と秒)。"""
import json, math, sys
from pathlib import Path
d = {}
for l in open(Path(__file__).resolve().parent / (sys.argv[1] if len(sys.argv) > 1 else "res_p58_s1_0_58.jsonl")):
    r = json.loads(l); d.setdefault(r["problem"], {})[r["cfg"]] = r
K = ("status", "nodes", "obj", "first_sol_obj"); same = 0; lg = []
for p, v in d.items():
    if len(v) < 2: print(p, "片方だけ"); continue
    R, J = v["R"], v["J"]; dn = R["status"] == J["status"] == "optimal"
    if dn: lg.append(math.log((J["time"] + 1) / (R["time"] + 1)))
    if all(R[k] == J[k] for k in K): same += 1; continue
    print(p, *(f"{k} {R[k]} / {J[k]}" for k in K + ("bound",)), "秒 %.1f / %.1f" % (R["time"], J["time"]), "最初の解の秒", R["first_sol_time"], J["first_sol_time"], sep=" | ")
print("問", len(d), "全部同じ", same, "両方解けた", len(lg), "秒の比 J/R (sgm, +1) %.4f" % math.exp(sum(lg) / len(lg)))
